from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="retail_lakehouse_pipeline",
    default_args=default_args,
    start_date=datetime(2026, 10, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["retail", "lakehouse"],
) as dag:
    ingest = BashOperator(task_id="ingest_bronze", bash_command="cd /opt/pipeline && python -m pipeline ingest")
    transform = BashOperator(task_id="transform_silver", bash_command="cd /opt/pipeline && python -m pipeline transform")
    model = BashOperator(task_id="model_gold", bash_command="cd /opt/pipeline && python -m pipeline model")
    quality = BashOperator(task_id="quality_gate", bash_command="cd /opt/pipeline && python -m pipeline quality")

    ingest >> transform >> model >> quality
