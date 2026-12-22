# Pruebas

Texto sin revisar.

La API usa `falcon.API` y firmas de middleware de falcon 1.4; con falcon 2.0 todas las peticiones
fallan. Tambien usa `cgi` y `crypt`, que Python 3.13 elimina. Las pruebas de la API completa se
ejecutan con Python 3.9 y las versiones de `requirements-pruebas.txt`, contra un PostgreSQL temporal
que el arnes (`arnes_pruebas.py`) crea en un directorio temporal y borra al terminar. Hacen falta los
binarios `initdb` y `pg_ctl`; no se toca ningun servidor existente.

```
python3.9 -m venv .venv/py39
.venv/py39/bin/pip install -r requirements-pruebas.txt
.venv/py39/bin/python -m unittest discover
```

`pyhash` no compila en entornos actuales: el arnes lo sustituye por un hash determinista, asi que las
pruebas no verifican los valores de CityHash. Sin las dependencias, las pruebas que las necesitan se
saltan; `test_decalaje` y `test_api_decalar` solo usan la biblioteca estandar.

`test_caracterizacion.py` compara las respuestas HTTP con `caracterizacion.json`, generado con el
`SampleApi.py` de un solo fichero. Los valores registrados incluyen los fallos que ya tenia ese codigo.
Despues solo se ha regenerado la entrada `swagger`, al documentar parametros nuevos.
