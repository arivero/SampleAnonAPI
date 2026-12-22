"""Recurso /agregar/{tabla}/."""
import datetime
import json
from collections import defaultdict

import numpy
import scipy.stats
from dateutil.parser import parse

import agregacion
import odata
from modelos import Lines, Sheet

#la motivacion principal para que exista la agregacion es que tanto el redondeo
#como el desplazamiento alteran los momentos de la distribucion, y el usuario
#de la api puede necesitar esa informacion. Ademas, como resultado extra, se generan
#estadisticas de las columnas adicionales
class Agrega:
    def on_get(self,req,resp,tabla):
        """
        ---
        summary: agrega tabla por intervalos
        tags: 
          - open
        parameters:
            - in: path
              name: tabla
              schema:
                 type: string
            - in: query
              name: interval
              schema:
                 type: integer
              description: longitud del muestreo en minutos
            - in: query
              name: from 
              schema:
                 type: string
              description: fecha de inicio, YYYY/MM/DDTHH:mm
            - in: query
              name: exclude 
              schema:
                 type: string
              description: excluir columnas en esta lista
            - in: query
              name: factor
              schema:
                  type: integer
              description: factor de escala de la agregacion respecto a la predefinida
            - in: query
              name: escalaTiempo
              schema:
                  type: integer
              description: ancho de las cestas de tiempo en minutos, multiplo de la resolucion
            - in: query
              name: escalaGeo
              schema:
                  type: integer
              description: ancho de las cestas geograficas en segundos de arco, multiplo de la resolucion
            - in: query
              name: grupos
              schema:
                  type: string
              description: columnas de tiempo o geografia por las que agrupar, o ninguno
            - in: query
              name: columnas
              schema:
                  type: string
              description: columnas de las que dar estadisticas
            - in: query
              name: estadisticos
              schema:
                  type: string
              description: media,varianza,desviacion,suma,mediana,cuantiles,minimo,maximo
            - in: query
              name: cuantiles
              schema:
                  type: string
              description: niveles entre 0 y 1 (default 0.25,0.5,0.75)
            - in: query
              name: poisson
              schema:
                  type: string
              description: si 1, ajuste de Poisson a los recuentos por intervalo de tiempo
            - in: query
              name: $select
              schema:
                  type: string
              description: OData, equivale a columnas
            - in: query
              name: $filter
              schema:
                  type: string
              description: OData, comparaciones unidas por and (vease CONSULTAS.md)
            - in: query
              name: $apply
              schema:
                  type: string
              description: OData, groupby((columna,...)), equivale a grupos
        responses:
           '200':
             description: resultado de la operacion
             content:
                application/json: 
                   schema:
                      type: object
        """

        print(tabla)
        #nota: se pueden excluir columnas de indice, ademas de columnas estadisticas
        #TO DO: se podria preparar una llamada con indicacion de binsizes y cosas asi, pero convendria estandarizar
        baseTable=Sheet.get(Sheet.name==tabla)
        if baseTable.estado=="activa":
            try:
                consulta=odata.Consulta(req.query_string, baseTable.fields, ("$select","$filter","$apply"))
                opciones=agregacion.Opciones(req.params, baseTable, consulta)
            except ValueError as e:
                resp.body=json.dumps({"error":str(e)})
                return
            try:
                respuesta=self.agrega(req, baseTable, opciones)
            except agregacion.Rechazo as e:
                #otros ValueError pueden citar valores sin redondear: no se publican
                resp.body=json.dumps({"error":str(e)})
                return
            resp.body=json.dumps(respuesta,indent=2)
        else:
            resp.body=json.dumps({"warning":"la tabla existe pero no esta activa"})

    def agrega(self,req,baseTable,opciones):
        base=baseTable.lines
        exclude= req.params.get('exclude','')
        if type(exclude)=='str':
          exclude=exclude.split(',')
        inicio=final=None
        if req.params.get('from','') > '':
            inicio=parse(req.params.get('from',''))
            if req.params.get('interval','') > '':
                final=inicio+datetime.timedelta(minutes=int(req.params.get('interval')))
        if opciones.k:
            #con minimo de grupo la ventana no puede cortar celdas (vease AGREGACION.md)
            margen=datetime.timedelta(seconds=1)
            if inicio:
                base=base.where(Lines.fechaBase > inicio-margen)
            if final:
                base=base.where(Lines.fechaBase < final+margen)
            filas=list(base)
            if inicio:
                filas=agregacion.en_ventana(filas,inicio,final,opciones.base_tiempo)
            filas,ocultas=agregacion.suprime(filas,opciones)
        else:
            if inicio:
                base=base.where(Lines.fechaBase > inicio)
            if final:
                base=base.where(Lines.fechaBase < final)
            filas,ocultas=list(base),None
        if opciones.filtro:
            #sobre valores ya redondeados: cada celda entra entera o no entra
            filas_filtradas=[i for i,row in enumerate(filas)
                             if odata.cumple(agregacion.redondeada(row.line,opciones),opciones.filtro)]
            filas=[filas[i] for i in filas_filtradas]
            if ocultas:
                ocultas=[ocultas[i] for i in filas_filtradas]

        series=None
        if opciones.poisson:
            series=agregacion.series_poisson(filas,opciones,lambda x: x in exclude,inicio,final)

        totalAgregacion=defaultdict(int)
        #la respuesta de siempre usa float32; los estadisticos pedidos, doble precision
        tipo=numpy.float32 if opciones.pedidos is None else numpy.float64
        agrupado=defaultdict(lambda: defaultdict(lambda:  numpy.empty(0,dtype=tipo)))
        #posiblemente seria mas eficaz hacer la agregacion en la BBDD, creando
        #una tabla temporal con las cestas o simplemente la linekey
        for i,row in enumerate(filas):
            line=dict(row.line)
            linekey=()
            for x in baseTable.blurDict:
                if x in exclude or not opciones.agrupa(x):
                  continue
                if x in line:
                    if baseTable.blurDict[x]=="geo":
                        coordBase=agregacion.cubo_geo(line[x],opciones.ancho_geo)
                        line[x]= float(line[x]) # (int(float(line[x])*60*60)-coordBase) / 3600
                        linekey+=(str(coordBase/3600),)
                    elif baseTable.blurDict[x]=="tiempo":
                        fecha=agregacion.fecha_de(line[x])
                        fechaBase=agregacion.cubo_tiempo(fecha.timestamp(),opciones.ancho_tiempo)
                        line[x]= fecha.timestamp()  #-fechaBase
                        linekey+= (datetime.datetime.fromtimestamp(fechaBase).isoformat(),)
            linekey=",".join(linekey)
            for k , v in line.items():
              if k in exclude or not opciones.con_estadistica(k) or (ocultas and k in ocultas[i]):
                  continue
              try:
                valor=float(v)
                #agrupado[linekey][k].append(valor)
                agrupado[linekey][k].resize(len(agrupado[linekey][k])+1)
                agrupado[linekey][k][-1]=valor
              except ValueError:
                pass
            totalAgregacion[linekey]+=1
        #sin opciones nuevas se conserva la respuesta de siempre (solo grupos con algun numero)
        claves=totalAgregacion if opciones.nuevas else agrupado
        response={}
        for index in claves:
          response[index]={"total":totalAgregacion[index]}
          for col,serie in agrupado.get(index,{}).items():
            if opciones.pedidos is not None:
                res=agregacion.estadisticos(serie,opciones.pedidos,opciones.cuantiles,opciones.k)
            else:
                res={"count": len(serie),
                    "avg": numpy.mean(serie).item() if len(serie) > 0 else -1,
                    "stdev": numpy.std(serie).item() if len(serie) > 1 else -1,
                  }
                if not opciones.k:  #los ajustes continuos revelan los extremos
                    res["expon"]=scipy.stats.expon.fit(serie)
                    res["weibull_min"]=scipy.stats.weibull_min.fit(serie)
                    res["pareto"]=scipy.stats.pareto.fit(serie)
            response[index][col]=res
        respuesta={"clavesAgregacion":baseTable.blurDict,"data":response}
        if series is not None:
            respuesta["poisson"]=series
        if opciones.k:
            respuesta["minGrupo"]=opciones.k
        return respuesta
