import webbrowser
from werkzeug.serving import make_server
from app import app, init
init()
server=make_server('127.0.0.1',5184,app,threaded=True)
print('MingZheng: http://127.0.0.1:5184/   Ctrl+C to stop')
webbrowser.open('http://127.0.0.1:5184/')
server.serve_forever()
