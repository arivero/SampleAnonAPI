"""Base de datos, modelos peewee y middleware de conexion."""
from peewee import *
from playhouse.postgres_ext import *

db = PostgresqlExtDatabase('movilidad', user='ayto',server_side_cursors=True) # password='', host='127.0.0.1')

class BaseModel(Model):
    class Meta:
        database = db

class PeeweeConnectionMW(object):
    def process_request(self, req, resp):
        if db.is_closed():
            db.connect()  #o    get_conn()

    def process_response(self, req, resp, resource):
        if resp.stream==None and not db.is_closed():
            db.close()


class Sheet(BaseModel):  
    name = CharField(unique=True)
    estado = CharField() #draft, aprobada, borrada, etc
    fields = ArrayField(CharField,index=False) # convert_values=True ??
    idsKeys = BinaryJSONField(index=False)
    blurDict = BinaryJSONField(index=False)
    info = JSONField(null=True)

class Lines(BaseModel):
    #este modelo puede ser lento al realizar sustituciones de lineas
    hoja = ForeignKeyField(Sheet,backref='lines') 
    fechaBase=TimestampField(index=True)
    lineId=CharField(primary_key=True) #tablename+linenumber. 
    line=BinaryJSONField(index=False) #disable GIN index (es un 30% de carga, podria dejarse opcional)

class UploadLog(BaseModel):
    fecha=DateTimeField(constraints=[SQL("DEFAULT (now())")]) #
    hoja= ForeignKeyField(Sheet,backref='history')
    nlines = IntegerField() ## no hace falta BigInteger, no hay tantas lineas
    options=BinaryJSONField(index=False)
    connectionInfo=BinaryJSONField()  

#
# Solo durante desarrollo: borramos todas las tablas y las reinicializamos
if False:
#if True:
    db.connect()
    db.drop_tables([Lines, UploadLog, Sheet])
    db.create_tables([Lines, UploadLog, Sheet],safe=False)

