"""Recursos /api/info/ y /api/{comando}/."""
import json

import falcon

import decalaje
from auth import validateAuth
from modelos import Sheet, UploadLog

class Info:
    def on_get(self,req,resp):
        """
        ---
        tags:
           - open
        description: comandos de informacion (list,log,..) Vease ademas /disponible para la info publica
        responses:
           '200':
                description: resultado de la operacion
        """
        respuesta=[]
        for row in Sheet:
          if not "DELETED" in row.name and row.estado=="activa":
                    respuesta.append({"tabla":row.name, "descr":row.info["descripcion"],
                         "campos":row.fields, "timeDeltas": row.info["timeDeltas"],
                        "redondeos":row.blurDict, "pseudonimizados":[x for x in row.idsKeys],
                         "mapa": decalaje.metadatos(row.info.get("mapa"),row.info.get("baseSeed",""))})
                    if row.info.get("minGrupo"):
                        respuesta[-1]["minGrupo"]=row.info["minGrupo"]
        resp.body=json.dumps(respuesta,indent=2)

@falcon.before(validateAuth)
class Manage:
    def on_get(self,req,resp,comando,usuario):
        """
        ---
        tags:
           - admin
        security:
            - claveSimple: []
        parameters:
            - in: path
              name: comando
              schema:
                 type: string
                 enum: [list,log]
                 example: list
        description: comandos de informacion (list,log,..) Vease ademas /disponible para la info publica
        responses:
           '200':
                description: resultado de la operacion
        """
        if comando=="list":
            respuesta=[]
            for row in Sheet:
                if not "DELETED" in row.name:
                    respuesta.append({"tabla":row.name,"campos:":row.fields,
                        "redondeos":row.blurDict, "info":row.info, "pseudonimizados":[x for x in row.idsKeys]})
            resp.body=json.dumps(respuesta)
        elif comando=="log":
            respuesta=[]
            for row in UploadLog:
                #if not "DELETED" in row.hoja.name:
                    respuesta.append([row.fecha.isoformat(),row.hoja.name,row.connectionInfo,row.nlines,row.options])
            resp.body=json.dumps(respuesta)
        else:
            print (comando)
