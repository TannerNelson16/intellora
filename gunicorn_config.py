import multiprocessing
import os


bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8580")
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "gthread"
threads = 2
timeout = 30
graceful_timeout = 30
accesslog = "-"
errorlog = "-"
