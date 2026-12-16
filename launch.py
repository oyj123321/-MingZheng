import webbrowser
from werkzeug.serving import make_server
from app import app, init
init()
server=make_server('127.0.0.1',5183,app,threaded=True)
print('MingZheng: http://127.0.0.1:5183/   Ctrl+C to stop')
webbrowser.open('http://127.0.0.1:5183/')
server.serve_forever()
