"""Recurso /decalar/{tabla}/."""
import datetime
import json

from dateutil.parser import parse

import decalaje
from mapas import move
from modelos import Lines, Sheet

class Decala:
    def on_get(self,req,resp,tabla):
        """
        ---
        summary: decala datos siguiendo una semilla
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
              name: from 
              schema:
                 type: string
              description: fecha de inicio, YYYYMMDDHHmm
        responses:
           '200':
             description: resultado de la operacion
             content:
                application/json: 
                   schema:
                      type: object
        """
        print(tabla)
        #seed=req.params.get('seed','0000')
        #la tabla de referencia puede compatibilizar tanto seed como ruido
        #si la seed de referencia es none entonces no se autoriza el Decalado.
        baseTable=Sheet.get(Sheet.name==tabla)
        if baseTable.estado=="activa":
            #if seed:
            #altTable=Sheet.get(Sheet.name==seed)
            #seed=altTable.info["baseSeed"]
            seed=baseTable.info["baseSeed"]
            interval=baseTable.info["timeDeltas"][2]
            base=baseTable.lines
            if req.params.get('from','') > '':
                iniciorango=parse(req.params.get('from',''))
                base=base.where(Lines.fechaBase > iniciorango)
                if req.params.get('interval','') > '':
                    finalrango=iniciorango+datetime.timedelta(minutes=int(req.params.get('interval')))
                    base=base.where(Lines.fechaBase<finalrango)

            base=base.limit(100000)
            mapa=baseTable.info.get("mapa") or {"tipo":"actual"}
            response=[]
            import random #HABRIA QUE USAR HASH PARA REPRODUCIR CADA COORDENADA
            for row in base:
                line=row.line
                for x in baseTable.blurDict:
                    if x in line:
                        if baseTable.blurDict[x]=="geo":
                            coordBase=int(float(line[x])*60*60) 
                            coordBase+= random.randrange(baseTable.info["geoDeltas"][2])
                            line[x]=coordBase / 3600
                        elif baseTable.blurDict[x]=="tiempo":
                            if mapa["tipo"]=="acotado":
                                try:
                                    fecha=decalaje.decala_fecha(parse(line[x]),seed,mapa["M"],mapa["delta"])
                                    line[x]=fecha.isoformat()
                                except (ValueError,OverflowError,TypeError):
                                    line[x]=None #una fecha inventada no cumpliria las cotas
                                continue
                            try:
                                fecha=parse(line[x])
                            except:
                                fecha=parse("1975-01-01 00:00:00.000")
                            unixtime=fecha.timestamp()
                            interval=baseTable.info["timeDeltas"][2]
                            fecha=datetime.datetime.fromtimestamp(move(unixtime,seed,interval))
                            line[x]=fecha.isoformat()

                response.append(line)
            resp.body=json.dumps({"data":response,"numlines":len(response),
                                  "mapa":decalaje.metadatos(mapa,seed)},indent=2)
        else:
            resp.body=json.dumps({"warning":"la tabla existe pero no esta activa"})
