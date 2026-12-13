FROM python_xapp_runner:i-release
WORKDIR /app
COPY lib /app/lib
COPY monitor.py /app/monitor.py
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python3", "-u", "/app/monitor.py"]
