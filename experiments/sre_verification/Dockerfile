FROM python:3.11-slim
WORKDIR /app
COPY sandbox.py /app/sandbox.py
USER 65532:65532
ENTRYPOINT ["python", "-B", "/app/sandbox.py", "check", "/sandbox"]
