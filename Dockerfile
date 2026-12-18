# Dockerfile: the web app as one container image (leg E2).
#
# A Dockerfile is the recipe for an image: a file system with Python, the app's packages and the app's
# code in it, which any host that runs containers can start. Build it from the repo's root:
#     docker build -t datum-app .
# and start it with its settings passed in, never written into the image:
#     docker run --rm -p 127.0.0.1:8000:8000 -e APP_ALLOW_OTHER_MACHINES=yes \
#         -e APP_ACCESS_CODE -e DATUM_PG_DSN -e ANTHROPIC_API_KEY datum-app
#
# Two things about that line, because each is a way to open the app by accident:
#   - `-p 127.0.0.1:8000:8000` publishes the port to this machine only. `-p 8000:8000` would
#     publish it on every network the machine is on, and with APP_ALLOW_OTHER_MACHINES=yes any
#     machine on the same Wi-Fi could then reach the access-code check, over plain http.
#   - `-e APP_ACCESS_CODE` with no `=value` hands over the value the shell already holds. A
#     secret typed as NAME=value on a command line is saved in the shell's history file. Give
#     the shell each value first with `read -s NAME` and `export NAME`, which keep it off the
#     screen and out of the history.
#
# What is NOT in the image, on purpose:
#   - any secret. The access code, the API key and the database address arrive as environment
#     variables when the container starts. No ENV or ARG line below names one, and
#     tests/test_container.py fails if one ever does.
#   - data/, tests/, docs/, the pipeline. Only two things are copied in: the list of packages and src/.
#     .dockerignore lists what stays out even if a later line copies more, and it lists each secrets
#     pattern for every folder, so a secrets file that was ever put under src/ is not copied with it.
#   - APP_ALLOW_OTHER_MACHINES. Every request to a container comes from another machine, so a
#     container needs that switch set to "yes" before it answers anyone but itself. Whoever starts
#     the container sets it, knowingly. Left out, the app answers 403 to everyone, which is the
#     closed side to fail on (working rule W8).

# The same Python as the Mac's virtual environment, in its small Debian form.
FROM python:3.12-slim

# No .pyc files written into the image, and log lines written at once and not held back.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    APP_HOST=0.0.0.0
# PYTHONPATH tells Python that the `datum` package is in /app/src, as `PYTHONPATH=src` does on the Mac.
# APP_HOST=0.0.0.0 makes the app listen on every network INSIDE the container, which is how the
# host's proxy reaches it: 127.0.0.1 in a container is the container itself. Who can reach the
# container from outside is decided by how its port is published, not by this line.

WORKDIR /app

# The packages first, in their own layer: Docker keeps a layer until its inputs change, so a change
# to the code does not download the packages again.
COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt

COPY src/ src/

# Run as an ordinary user and not as root, so a fault in the app cannot change the image's own files.
RUN useradd --system --no-create-home datum
USER datum

# The port the app listens on when the host sets no PORT. A note for whoever runs the image: it opens nothing.
EXPOSE 8000

# serve.py reads APP_HOST and PORT, refuses to start without APP_ACCESS_CODE unless APP_PUBLIC is "yes" (decision d37), and hands over to Uvicorn.
CMD ["python", "-m", "datum.web.serve"]
