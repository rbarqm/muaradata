from ..drivers.clickhouse.driver import ClickHouseDriver
from ..drivers.postgresql.driver import PostgresDB
from ..drivers.mysql.driver import MySQLConnector
from ..drivers.mariadb.driver import MariaDBConnector

REGISTRY = {
    "clickhouse": ClickHouseDriver,
    "postgresql": PostgresDB,
    "mysql": MySQLConnector,
    "mariadb": MariaDBConnector,
}
