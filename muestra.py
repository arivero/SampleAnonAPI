"""Recurso /sample/{tabla}/."""
import datetime
import json

from dateutil.parser import parse

import odata
from modelos import Lines, Sheet, fn

class Sample:
    def on_get(self,req,resp,tabla):

        """
        ---
        summary: Muestrea una tabla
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
              description: muestreo en minutos
            - in: query
              name: sample
              schema:
                 type: string
              description: proporcion de muestreo, tanto por uno
            - in: query
              name: from 
              schema:
                 type: string
              description: fecha de inicio, YYYY/MM/DDTHH:mm
            - in: query
              name: $select
              schema:
                 type: string
              description: OData, columnas a devolver
            - in: query
              name: $filter
              schema:
                 type: string
              description: OData, comparaciones unidas por and sobre los valores publicados
            - in: query
              name: $top
              schema:
                 type: integer
              description: OData, numero maximo de filas (hasta 3600)
              
        responses:
           '200':
             description: resultado de la operacion
             content:
                application/json: 
                   schema:
                      type: object
        """
        #pass

        print(tabla)
        sampleFactor=req.params.get('sample','1.0')
        #base=Lines.select(Lines.line).where(Lines.hoja.name==tabla)
        baseTable=Sheet.get(Sheet.name==tabla)
        if baseTable.estado=="activa":
            try:
                consulta=odata.Consulta(req.query_string, baseTable.fields, ("$select","$filter","$top"))
            except ValueError as e:
                resp.body=json.dumps({"error":str(e)})
                return
            maximo=3600 if consulta.top is None else min(consulta.top,3600)
            base=baseTable.lines
            if req.params.get('from','') > '':
                iniciorango=parse(req.params.get('from',''))
                base=base.where(Lines.fechaBase > iniciorango)
                if req.params.get('interval','') > '':
                    finalrango=iniciorango+datetime.timedelta(minutes=int(req.params.get('interval')))
                    base=base.where(Lines.fechaBase<finalrango)

            base=base.where(fn.Random()<sampleFactor)
            if consulta.filtro is None:
                base=base.limit(maximo)
            else:   #el limite se aplica despues de filtrar
                base=base.iterator()
            response=[]
            for row in base:
                if len(response) >= maximo:
                    break
                line=row.line
                for x in baseTable.blurDict:
                    if x in line:
                        if baseTable.blurDict[x]=="geo":
                            coordBase=int(float(line[x])*60*60) 
                            coordBase-= coordBase % baseTable.info["geoDeltas"][0]
                            line[x]=coordBase / 3600
                        elif baseTable.blurDict[x]=="tiempo":
                            try:
                                fecha=parse(line[x])
                            except:
                                fecha=parse("1975-01-01 00:00:00.000")
                            fechaBase=fecha.timestamp()
                            fechaBase-= fechaBase % (baseTable.info["timeDeltas"][0]) 
                            line[x]=datetime.datetime.fromtimestamp(fechaBase).isoformat()


                if consulta.filtro and not odata.cumple(line,consulta.filtro):
                    continue
                if consulta.select is not None:
                    line=dict((k,v) for k,v in line.items() if k in consulta.select)
                response.append(line)
            resp.body=json.dumps({"data":response,"numlines":len(response)},indent=2)
        else:
            resp.body=json.dumps({"warning":"la tabla existe pero no esta activa"})
