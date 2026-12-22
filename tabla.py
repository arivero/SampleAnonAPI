"""Recurso /tabla/{tabla}: administracion de tablas."""
import csv
import io
import json
import secrets
import crypt

import falcon

import decalaje
import enlaces
from auth import validateAuth
from flujos import csvStream
from lotes import makeBatch
from modelos import DoesNotExist, Lines, Sheet, UploadLog, db

@falcon.before(validateAuth)
class Table:
    def on_get(self,req,resp,tabla,usuario):
        """
        ---
        tags:
           - admin
           - csv
        security:
            - claveSimple: []
        summary: Extrae una tabla, neceista privilegios administracion
        parameters:
            - in: path
              name: tabla
              schema:
                  type: string
              description: nombre de la tabla 
        responses:
           '200':
             content:
                text/csv: 
                   schema:
                      type: string
                application/json: 
                   schema:
                      type: object
        """
        if Sheet.select().where(Sheet.name==tabla).exists():
            t=Sheet.get(Sheet.name==tabla)
            ignored=[k for k in  t.idsKeys if t.idsKeys[k]==""]
            fields=[x for x in t.fields if x not in ignored]
            resp.content_type='text/csv'
            query=Lines.select().where(Lines.hoja==t)
            cursor=query.iterator()
            resp.stream=csvStream(cursor,fields) #resp_line
        else:
            resp.body=json.dumps({"NoExiste":tabla})

    #def on_put(self,req,resp,tabla):
    #    """
    #    ---
    #    tags:
    #              - admin
    #               - csv
    #    security:
    #        - claveSimple: []
    #    summary: sustituye con una tabla que sea similar a la producida por GET!!
    #    """
    #    pass

    #patch en general permite cambiar el meta de la tabla sin borrarla
    def on_patch(self,req,resp,tabla,usuario):
        """
        ---
        summary: cambia el estado de una tabla (la activa)
        tags:
            - admin
        security:
            - claveSimple: []
        parameters:
            - in: path
              name: tabla
              schema:
                  type: string
              description: nombre de la tabla 
            - in: query
              name: timeDeltas
              schema:
                  type: string
              description: redondeo de tiempos
            - in: query
              name: geoDeltas
              schema:
                  type: string
              description: redondeo de coordenadas
            - in: query
              name: estado
              schema:
                  type: string
              description: nuevo estado de la tabla (default:activa)
            - in: query
              name: descripcion
              schema:
                  type: string
              description: descripcion de la tabla
            - in: query
              name: minGrupo
              schema:
                  type: integer
              description: tamaño minimo de grupo en /agregar (0 lo quita; por defecto no hay)
            - in: query
              name: familia
              schema:
                  type: string
              description: tabla de la que copia la semilla y el mapa de decalado
            - in: query
              name: enlazable
              schema:
                  type: string
                  enum: [si, "no"]
              description: si no, su semilla no se puede copiar a otras tablas (default si)
            - in: query
              name: rotar
              schema:
                  type: string
                  enum: [tabla, familia]
              description: semilla nueva para la tabla o para todas las que la comparten
            - in: query
              name: mapa
              schema:
                  type: string
                  enum: [actual, acotado]
              description: mapa de decalado (default actual)
            - in: query
              name: M
              schema:
                  type: integer
              description: mapa acotado, separacion entre nodos en segundos (default 4096)
            - in: query
              name: delta
              schema:
                  type: integer
              description: mapa acotado, desplazamiento maximo en segundos, menor que M/2 (default M/4)
        responses:
           '200':
             description: resultado de la operacion
        """
        try:
            t=Sheet.get(Sheet.name==tabla) 
            t.estado="activa" if req.params.get("estado",'')=='' else req.params["estado"]
            info=t.info
            print(req.params)
            if req.params.get("descripcion",'') > '':
              info["descripcion"]=req.params["descripcion"]
            if req.params.get("timeDeltas",'') >'':
              tiempos=[int(x)*60 for x in req.params["timeDeltas"].split(',')]
              if len(tiempos)==1:
                tiempos.append(10*tiempos[0])
              if len(tiempos)==2:
                 tiempos.append(10*tiempos[1])     
              info["timeDeltas"]=tiempos
            if req.params.get("geoDeltas",'') >'':
              tiempos=[int(x) for x in req.params["geoDeltas"].split(',')]
              if len(tiempos)==1:
                tiempos.append(10*tiempos[0])
              if len(tiempos)==2:
                 tiempos.append(2*tiempos[1])     
              info["geoDeltas"]=tiempos 
            familia=req.params.get("familia",'')
            opciones=[req.params.get(k,'') for k in ("mapa","M","delta")]
            try:
              if familia:
                if not isinstance(familia,str):   #falcon convierte "a,b" en lista
                  raise ValueError("familia admite una sola tabla")
                if any(opciones):
                  raise ValueError("familia copia el mapa: no admite mapa, M ni delta")
                try:
                  origen=Sheet.get(Sheet.name==familia)
                except DoesNotExist:
                  raise ValueError("no existe la tabla familia "+familia)
                enlaces.comprueba_origen(origen,Sheet.select())
                infoFamilia=origen.info
                info["baseSeed"]=infoFamilia["baseSeed"]
                info["mapa"]=infoFamilia.get("mapa",{"tipo":"actual"})
              elif any(opciones):
                info["mapa"]=decalaje.configura(info.get("mapa"),*opciones)
            except (ValueError,TypeError) as e:
              resp.body=json.dumps({"error":str(e)})
              return
            enlazable=req.params.get("enlazable",'')
            rotar=req.params.get("rotar",'')
            if enlazable not in ('',"si","no"):
              resp.body=json.dumps({"error":"enlazable es si o no"})
              return
            if rotar and (rotar not in enlaces.ALCANCES or familia or any(opciones)):
              resp.body=json.dumps({"error":"rotar es tabla o familia, sin familia, mapa, M ni delta"})
              return
            if enlazable=="no":
              info["enlazable"]=False
            elif enlazable=="si":
              info.pop("enlazable",None)
            if req.params.get("minGrupo",''):
              try:
                minimo=int(req.params["minGrupo"])
                if minimo<0 or minimo==1:
                  raise ValueError
              except (ValueError,TypeError):
                resp.body=json.dumps({"error":"minGrupo es 0 (sin minimo) o un entero mayor que 1"})
                return
              if minimo:
                info["minGrupo"]=minimo
              else:
                info.pop("minGrupo",None)
            info["nlineas"]=t.lines.count() #esto igual habria que ponerlo en subproceso
            t.info=info            
            respuesta={"Activar":t.name,"info":info}
            with db.atomic():
              if rotar:
                respuesta["rotadas"]={}
                for otra,antes,despues in enlaces.rota(t,rotar,Sheet.select()):
                  otra.save()
                  ids={"id_anterior":antes,"id_nuevo":despues}
                  respuesta["rotadas"][otra.name]=ids
                  UploadLog(hoja=otra,nlines=-1,connectionInfo={'user':usuario},
                            options=dict(ids,comando="rotar semilla")).save()
                respuesta["info"]=t.info
              t.save()
              UploadLog(hoja=t,nlines=-1,connectionInfo={'user':usuario},options={"comando":"activar tabla"}).save()
            resp.body=json.dumps(respuesta)
        except DoesNotExist:
            resp.body=json.dumps({"NoExiste":tabla})
    def on_post(self,req,resp,tabla,usuario):
        """
        ---
        summary: Crea una tabla, especificando tipo de columnas
        tags:
            - admin
            - csv
        security:
            - claveSimple: []
        requestBody:
           content:
              multipart/form-data:
                 schema:
                    type: object
                    properties:
                       fileName:
                          type: file
                          format: binary
                          description: fichero csv
                       geo:
                          type: string
                          description: columnas que especifican geo, para suavizarlas
                       tiempo:
                          type: string
                          description: columna que especifica tiempo
                       linea:
                          type: string
                          description: columna que indica el numero de linea
                       ids:
                          type: string
                          description: columnas que deben ser pseudoanonimizadas
                       ignore:
                          type: string
                          description: columnas que deben ser ignoradas      
        parameters:
            - in: path
              name: tabla
              schema: 
                  type: string
              description: la tabla que se quiere actualizar
            - in: query
              name: salt
              schema:
                  type: string
              description: salt para pseudonimizado

        responses:
           '200':
             description: resultado de la operacion
             content:
                application/json: 
                   schema:
                      type: object
        """
        print(req.query_string, req.path, req.auth)
        print(req.content_type)
        import cgi
        env = req.env
        env.setdefault('QUERY_STRING', '')
        form = cgi.FieldStorage(fp=req.stream,environ=env) #ojo a https://falcon.readthedocs.io/en/stable/user/faq.html?highlight=multipart
        linecount=0
        salt=req.params.get("salt","") #una opcion es ademas concatenar el usuario que sube la tabla
        blur=dict()
        idsKeyDict=dict()
        for x in form['geo'].value.split(','):
            if len(x) > 0: blur[x]='geo'
        for x in form['tiempo'].value.split(','):
            if len(x) > 0: blur[x]='tiempo'
        for x in form['ids'].value.split(','):
            if len(x) > 0: idsKeyDict[x]=crypt.mksalt(crypt.METHOD_MD5) #unix only? #use secrets.randbits
        for x in form['ignore'].value.split(','):
            if len(x) > 0: idsKeyDict[x]= ""
        numlinea=form['linea'].value
        infoDict=dict()
        infoDict["timeDeltas"]=[12*60,3600,4096] 
        infoDict["geoDeltas"]=[20,20,20]
        infoDict["descripcion"]=""
        #if familia:
        #AltTable=Sheet.get...
        #altInfoDict=altTable.info
        #infoDict["baseSeed"]=altInfoDict["baseSeed"]
        infoDict["baseSeed"]=secrets.token_hex(12)
        Sheet.insert(name=tabla,estado="borrador",fields=dict(),idsKeys=idsKeyDict,blurDict=blur,info=infoDict).on_conflict(
            conflict_target=[Sheet.name],
            preserve=[],#[Sheet.fields,Sheet.idsKeys],
            update={Sheet.blurDict: Sheet.blurDict.concat(blur),},  
            ).execute()

        #oldKeys=Sheet.get(Sheet.name==tabla).idsKeys
        #idsKeyDict.update(oldKeys)
        #Sheet.get(Sheet.name==tabla).update(idsKeys=idsKeyDict).execute()

        t=Sheet.get(Sheet.name==tabla)
        idsKeyDict.update(t.idsKeys)
        t.idsKeys=idsKeyDict
        t.save()

        linetime="1970-01-01 00:00:00.000"

        if len(form['tiempo'].value)>0:
            timefield=form['tiempo'].value.split(',')[0]
        else:
            timefield=None


        if form['fileName'].filename:
            print(form['fileName'].type) #text/csv
            data=[]
            for line in csv.DictReader(io.TextIOWrapper(form['fileName'].file), delimiter=';',
                    quoting=csv.QUOTE_MINIMAL, quotechar='"'):
                linecount = linecount + 1
                if linecount==1: 
                    t.fields=line.keys()
                    t.save()
                    print(line.keys())
                if timefield:
                    linetime=line.get(timefield,linetime)
                bulkTupleElem=( linetime, tabla+str(line.get(numlinea,linecount)), line)
                if linecount < 5: 
                    print(bulkTupleElem)
                data.append(bulkTupleElem)
                if linecount % 10000 ==0 and len(data) > 0 :
                    makeBatch(data,t,salt)
                    data=[]
                    if linecount % 100000 == 0: print (linecount, " lineas ")
            if len(data) > 0:  
                makeBatch(data,t,salt)
        UploadLog(hoja=t,nlines=linecount,connectionInfo={'user':usuario},options=dict((k,form[k].value) for k in form.keys() if k!='fileName')).save()
        resp.body=json.dumps({"numlines":linecount})


    def on_delete(self,req,resp,tabla,usuario):
        """
        ---
        summary: borra una tabla
        tags:
          - admin
        security:
            - claveSimple: []
        parameters:
            - in: path
              name: tabla
              schema: 
                  type: string
              description: la tabla que se quiere actualizar
            - in: query
              name: full
              schema:
                  type: string
              description: si true, borra ademas la info y el log
        responses:
           '200':
             content:
                application/json: 
                   schema:
                      type: object

        """
        print (tabla)
        
        try:
            t=Sheet.get(Sheet.name==tabla)
            #t.lines.delete()
            q=Lines.delete().where(Lines.hoja==t)
            q.execute()
            #t.idsKeys={}
            #t.blurDict={}
            #t.fields=[]
            t.name=t.name+"_DELETED_"+str(t.id)
            t.estado="borrada"
            t.save()
            UploadLog(hoja=t,nlines=-1,connectionInfo={'user':usuario},options={"comando":"delete"}).save()
            resp.body=json.dumps({"savedName":t.name})
        except DoesNotExist:
            resp.body=json.dumps({"NoExiste":tabla})
