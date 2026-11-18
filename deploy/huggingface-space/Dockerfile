# SMMCI backend for a Hugging Face Space (Docker SDK, free CPU hardware).
# The Space runs one container: the FastAPI server, which itself starts the
# persistent analysis worker as a subprocess. Hugging Face routes HTTPS
# traffic to port 7860 and runs the container as user 1000.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    HF_HOME=/home/user/.cache/huggingface \
    PORT=7860

RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app

# CPU-only PyTorch (much smaller than the default CUDA build), then the rest.
RUN pip install --user torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY --chown=user requirements-deploy.txt .
RUN pip install --user -r requirements-deploy.txt

COPY --chown=user app ./app
COPY --chown=user start.sh ./start.sh

EXPOSE 7860
CMD ["sh", "./start.sh"]
