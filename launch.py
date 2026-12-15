import webbrowser
from werkzeug.serving import make_server
from app import app, init_db
init_db()
server=make_server('127.0.0.1',5179,app,threaded=True)
print('MingZheng: http://127.0.0.1:5179/   Ctrl+C to stop')
webbrowser.open('http://127.0.0.1:5179/')
server.serve_forever()
