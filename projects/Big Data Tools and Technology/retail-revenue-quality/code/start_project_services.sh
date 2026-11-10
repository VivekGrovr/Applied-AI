#!/usr/bin/env bash
# Run after the prerequisites in RUN_INSTRUCTIONS.md. All services bind to loopback.
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
runtime_dir="${RETAIL_RUNTIME:-$HOME/retail_runtime}"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-17-openjdk-arm64}"
export HADOOP_HOME="$runtime_dir/hadoop-3.4.2"
export HADOOP_CONF_DIR="$runtime_dir/hadoop-conf"
export HADOOP_LOG_DIR="$runtime_dir/hadoop-logs"
export HADOOP_PID_DIR="$runtime_dir/hadoop-pids"
mkdir -p "$runtime_dir"/{mongo-data,hadoop-conf,hadoop-logs,hadoop-pids,hdfs-name,hdfs-data,mariadb} "$project_dir/results"
command -v mariadb-install-db >/dev/null
test -x "$HADOOP_HOME/bin/hdfs"
mongo_binary="$runtime_dir/mongodb-linux-aarch64-ubuntu2404-8.0.4/bin/mongod"
test -x "$mongo_binary"

# Use the existing MariaDB server; configure the project-only database and .env first.
test -f "$project_dir/.env"
if [ ! -f "$runtime_dir/mongo-data/mongod.lock" ] || ! kill -0 "$(cat "$runtime_dir/mongo-data/mongod.lock")" 2>/dev/null; then
  "$mongo_binary" --dbpath "$runtime_dir/mongo-data" --bind_ip 127.0.0.1 --port 27017 --wiredTigerCacheSizeGB 0.25 --fork --logpath "$runtime_dir/mongodb.log"
fi
cat > "$HADOOP_CONF_DIR/core-site.xml" <<XML
<configuration><property><name>fs.defaultFS</name><value>hdfs://127.0.0.1:9000</value></property></configuration>
XML
cat > "$HADOOP_CONF_DIR/hdfs-site.xml" <<XML
<configuration>
<property><name>dfs.replication</name><value>1</value></property>
<property><name>dfs.namenode.name.dir</name><value>file://$runtime_dir/hdfs-name</value></property>
<property><name>dfs.datanode.data.dir</name><value>file://$runtime_dir/hdfs-data</value></property>
<property><name>dfs.namenode.http-address</name><value>127.0.0.1:9870</value></property>
<property><name>dfs.datanode.address</name><value>127.0.0.1:9866</value></property>
<property><name>dfs.datanode.http.address</name><value>127.0.0.1:9864</value></property>
<property><name>dfs.datanode.ipc.address</name><value>127.0.0.1:9867</value></property>
<property><name>dfs.datanode.hostname</name><value>127.0.0.1</value></property>
<property><name>dfs.client.use.datanode.hostname</name><value>true</value></property>
</configuration>
XML
if [ ! -f "$runtime_dir/hdfs-name/current/VERSION" ]; then
  "$HADOOP_HOME/bin/hdfs" namenode -format -nonInteractive > "$runtime_dir/hdfs-format.log" 2>&1
fi
if ! "$HADOOP_HOME/bin/hdfs" dfs -ls / > /dev/null 2>&1; then
  "$HADOOP_HOME/bin/hdfs" --daemon start namenode
fi
if ! "$HADOOP_HOME/bin/hdfs" dfsadmin -report 2>/dev/null | grep -q 'Live datanodes (1)'; then
  "$HADOOP_HOME/bin/hdfs" --daemon start datanode
fi
cat > "$project_dir/runtime_env.sh" <<ENV
export JAVA_HOME="$JAVA_HOME"
export HADOOP_HOME="$HADOOP_HOME"
export HADOOP_CONF_DIR="$HADOOP_CONF_DIR"
export HADOOP_LOG_DIR="$HADOOP_LOG_DIR"
export HADOOP_PID_DIR="$HADOOP_PID_DIR"
export PATH="\$HADOOP_HOME/bin:\$HOME/.local/bin:\$PATH"
export SPARK_LOCAL_IP=127.0.0.1
ENV
printf 'Project services started. Source runtime_env.sh before loading HDFS.\n'
