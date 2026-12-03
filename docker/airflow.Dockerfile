FROM apache/airflow:2.10.5-python3.11

ARG AIRFLOW_VERSION=2.10.5
ARG PYTHON_VERSION=3.11
ARG CONSTRAINTS=https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt

USER airflow
COPY requirements/airflow.txt /tmp/requirements-airflow.txt
# Pipeline libs pinned to Airflow's tested constraints (keeps SQLAlchemy/pandas compatible)
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements-airflow.txt --constraint "${CONSTRAINTS}"

# Team 2 (AI): CPU-only torch + transformers. Set --build-arg INSTALL_AI=false to skip while testing.
ARG INSTALL_AI=true
COPY requirements/ai.txt /tmp/requirements-ai.txt
RUN if [ "$INSTALL_AI" = "true" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
      pip install --no-cache-dir -r /tmp/requirements-ai.txt ; \
    fi
