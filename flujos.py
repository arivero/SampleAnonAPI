"""Generadores para enviar CSV por partes."""
import csv
import io
import os

from modelos import db

#Esta clase es para que falcon mande un aviso una vez ha 
#terminado de mandar el fichero. Posiblemente habria que sustituirlo por algo
#mas async/await en el on_get
class closingMap(map):
  def close(self):
    print("fichero enviado")
    db.close()

#en cualquier caso, usar un map es lento para enviar la respuesta,
#asi que toca usar generadores

def csvPipedStream(cursor,fields):
  k=0
  r,w=os.pipe()
  wfile=open(w,'w',4096*100)
  wr=csv.writer(wfile,delimiter=';')
  rd=open(r,'rb',0)
  wr.writerow(fields)
  for elem in cursor:
    wr.writerow([elem.line.get(x,"NULL") for x in fields]) 
    k=k+1 
    if k % 60 == 0:  #mejor 100 o 200
      wfile.flush() 
      yield os.read(r,4096*100)
      #yield rd.readline()
  db.close()

def csvStream(cursor,fields):
  k=0
  w=io.StringIO() 
  wr=csv.writer(w,delimiter=';')
  wr.writerow(fields)
  for elem in cursor:
    wr.writerow([elem.line.get(x,"NULL") for x in fields]) 
    k=k+1 
    if k % 1200 == 0:  #basta con 120, esto gasta mas memoria
      yield bytes(w.getvalue(),'utf-8')
      w.seek(0)
      w.truncate()
  if k % 1200 != 0:
    yield bytes(w.getvalue(),'utf-8')
  db.close()
