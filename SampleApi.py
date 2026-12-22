"""Punto de entrada de la API (gunicorn SampleApi:app): registra las rutas.

El codigo esta repartido por funciones:
  modelos.py     base de datos y modelos       aplicacion.py  falcon y OpenAPI
  auth.py        clave de administrador        lotes.py       insercion de lineas
  flujos.py      salida CSV                    mapas.py       mapa actual de decalado
  decalaje.py    mapa acotado e identificador  tabla.py       /tabla
  enlaces.py     politica de tablas enlazadas y rotacion
  muestra.py     /sample                       agrega.py      /agregar
  agregacion.py  opciones de /agregar
  odata.py       subconjunto de OData ($select, $filter...)
  decala.py      /decalar                      info.py        /api
"""
import json

from falcon_swagger_ui import register_swaggerui_app #ojo, necesita version reciente del javascript

from agrega import Agrega
from aplicacion import app, spec
from decala import Decala
from info import Info, Manage
from modelos import Lines, Sheet, UploadLog, db
from muestra import Sample
from tabla import Table

table_resource=Table()
app.add_route("/tabla/{tabla}",table_resource)
spec.path(resource=table_resource)

sample_resource=Sample()
app.add_route("/sample/{tabla}/",sample_resource)
spec.path(resource=sample_resource)

agrega_r=Agrega()
app.add_route("/agregar/{tabla}/",agrega_r)
spec.path(resource=agrega_r)

decala_r=Decala()
app.add_route("/decalar/{tabla}/",decala_r)
spec.path(resource=decala_r)

manage_resource=Info()
app.add_route("/api/info/",manage_resource)
spec.path(resource=manage_resource)

manage_resource=Manage()
app.add_route("/api/{comando}/",manage_resource)
spec.path(resource=manage_resource)

#from pprint import pprint
#pprint(spec.to_dict())

class StaticResource(object):
    def on_get(self, req, resp ):
        resp.body=json.dumps(spec.to_dict())
app.add_route('/static/swagger.json', StaticResource())
SWAGGERUI_URL = '/browser'  
register_swaggerui_app(
    app, SWAGGERUI_URL, '/static/swagger.json',
    page_title='Api Anonimizada de Movilidad',
    favicon_url='https://falconframework.org/favicon-32x32.png',
)
