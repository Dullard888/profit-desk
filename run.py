"""Local launcher. Let the operating system assign a free port."""
import socket
import uvicorn

if __name__ == "__main__":
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host, port = listener.getsockname()
        print(f"Open http://{host}:{port}/ after startup", flush=True)
        uvicorn.Server(uvicorn.Config("app.main:app")).run(sockets=[listener])
