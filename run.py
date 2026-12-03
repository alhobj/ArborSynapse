import argparse
import sys
from threading import Thread
import webbrowser

from werkzeug.serving import make_server

from server.studentdash.teacher import create_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--open-browser', action='store_true')
    parser.add_argument('--stop-on-input-close', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    host, port = '127.0.0.1', 5001
    address = f'http://{host}:{port}/'
    with make_server(host, port, create_app(), threaded=True) as server:
        print(f'ArborSynapse: {address}', flush=True)
        if args.open_browser:
            Thread(target=webbrowser.open, args=(address,), daemon=True).start()
        if args.stop_on_input_close:
            def wait_for_launcher():
                sys.stdin.buffer.read()
                server.shutdown()

            Thread(target=wait_for_launcher, daemon=True).start()
        server.serve_forever()


if __name__ == '__main__':
    main()
