"""Insercion por lotes de las lineas subidas."""
import crypt

from ciso8601 import parse_datetime

from modelos import Lines

def makeBatch(data,t,salt):
    datalot=[]
    conflictset=set()
    idsKeyDict=t.idsKeys
    for linetime,lineid,line in data:
        #print(line,idsKeyDict)
        for k in idsKeyDict:
                    if k in line:
                        if idsKeyDict[k]=="":
                            del line[k]
                        else:
                            line[k]=crypt.crypt(line[k]+salt,idsKeyDict[k])
                            #alternativas:
                            #sha512_crypt.encrypt(line[k]+salt salt=ids[k][1:], rounds=5000)
                            #hashlib...
        if lineid not in conflictset:
          parsedTupleElem=(t,
                   parse_datetime(linetime), #dateparser.parse(linetime),
                   lineid,
                   line)
          datalot.append(parsedTupleElem)
          conflictset.add(lineid) #VALUES no admite varios conflict, usamos solo el primero
    Lines.insert_many(datalot,fields=[Lines.hoja,Lines.fechaBase,Lines.lineId,Lines.line]).on_conflict(
                       conflict_target=Lines.lineId,
                       preserve=[Lines.hoja,Lines.fechaBase,Lines.line]).execute()
