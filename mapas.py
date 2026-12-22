"""Mapa actual de decalado temporal y geografico. El mapa acotado esta en decalaje.py."""
import sys

import pyhash

hasher=pyhash.city_64()
#consider xxhash? https://pypi.org/project/xxhash/  
#Cityhash? Others? https://www.reddit.com/r/programming/comments/700xiv/xxhash_extremely_fast_noncryptographic_hash/

#para mover los intervalos temporales, no tengo claro si hasher es overkill
#(y nos bastaria con numericos, https://stackoverflow.com/questions/664014/what-integer-hash-function-are-good-that-accepts-an-integer-hash-key)
#o si es underkill, y tendriamos que usar calidad criptografica
#Para otras ideas, google Monte Carlo generation of monotonic functions
def move(seconds,seed="",multiplo=4096):
    multiplo=4096 #o random basado en seed. En cualquier caso, si es demasiado alto ojo porque 
                  #la escala podria recuperarse por estadistica. Por esto mismo fijamos las seeds posibles
    inferior=(int(seconds ) // multiplo) * multiplo #or secret floor function
    mapinferior=inferior+ (hasher(inferior.to_bytes(4,byteorder=sys.byteorder),seed) % multiplo )- multiplo//2
    superior=inferior+multiplo #or secret ceil function
    mapsuperior=superior+ (hasher(superior.to_bytes(4,byteorder=sys.byteorder),seed) % multiplo) - multiplo//2
    escala=(mapsuperior-mapinferior)/multiplo #or secret interpolator, bezier-like
    seconds=(seconds-inferior)*escala + mapinferior
    return seconds

def moveLatLon(point,seed=""):
  #from geopy.distance import geodesic
  #unimplemented
  #se podria considerar, aparte de ruido aleatorio,
  #el moverlo mediante una version bidimensional de move
  #o con el propio move en la linea de Peano-Hilbert que usa google maps
  pass
