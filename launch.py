import webbrowser
from werkzeug.serving import make_server
from app import app, init
init()
server=make_server('127.0.0.1',5181,app,threaded=True)
print('MingZheng: http://127.0.0.1:5181/   Ctrl+C to stop')
webbrowser.open('http://127.0.0.1:5181/')
server.serve_forever()
