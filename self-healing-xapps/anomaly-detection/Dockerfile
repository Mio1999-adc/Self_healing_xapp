FROM python:3.12-alpine
LABEL org.selfhealing.component="anomaly-detection"
WORKDIR /app
COPY common/algorithms.py common/service.py /app/
ENV PYTHONUNBUFFERED=1 ROLE=anomaly-detection NO_PROXY=*
USER 65534:65534
ENTRYPOINT ["python", "-u", "/app/service.py"]
