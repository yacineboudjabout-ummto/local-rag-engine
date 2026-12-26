# Built from the repository root: docker compose build
FROM python:3.12-slim

RUN useradd --create-home --uid 1000 rag && mkdir /data /models && chown rag /data /models
WORKDIR /srv/backend
# The processor build of PyTorch: the default one brings several GB of graphics card libraries.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch
COPY backend/pyproject.toml ./
# With an empty package first, so that a change of the code does not install everything again.
RUN mkdir app && touch app/__init__.py && pip install --no-cache-dir -e .
COPY backend/app ./app
COPY examples /srv/examples

USER rag
ENV RAG_DATA_DIR=/data HF_HOME=/models RAG_HOST=0.0.0.0
EXPOSE 8000
CMD ["python", "-m", "app.main"]
