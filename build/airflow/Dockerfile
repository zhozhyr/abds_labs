FROM apache/airflow:3.1.0

RUN pip install --no-cache-dir "apache-airflow==3.1.0" "clickhouse-connect==0.8.18"

COPY start.sh configure.py healthcheck.py /opt/airflow/
CMD ["bash", "/opt/airflow/start.sh"]
