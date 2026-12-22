"""Autenticacion del administrador."""
from base64 import b64decode
from hashlib import sha512

import falcon

sha512hexdigestedAdmin='76ccf93088e27687b85d1ae484610a60614684d6bdcf4999832e07414c01f795f7f2c64538b7289ede467a23a2663a1481f8dec35b4e6280f3d9a707e6cf19f4'
def validateAuth(req, resp, resource, params):
    token = req.get_header('Authorization')
    if token is None:
            description = ('Please provide an auth token '
                           'as part of the request.')
            raise falcon.HTTPUnauthorized('Auth token required', description)
    user,password=b64decode(token.split()[1]).split(b':')
    if sha512(password).hexdigest()!=sha512hexdigestedAdmin:
        description = ('wrong password')
        raise falcon.HTTPUnauthorized('Authentication required',description)
    params['usuario']=str(user,'utf-8')
