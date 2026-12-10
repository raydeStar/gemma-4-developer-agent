"""Read only the Parquet footer of the Nebius trajectory file (schema, row groups) over HTTP range requests."""
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

PATH = "datasets/nebius/SWE-rebench-openhands-trajectories/trajectories.parquet"
fs = HfFileSystem()
with fs.open(PATH, "rb") as f:
    meta = pq.ParquetFile(f).metadata
    print("rows", meta.num_rows, "row groups", meta.num_row_groups)
    print(pq.ParquetFile(f).schema_arrow)
    rg = meta.row_group(0)
    print("row group 0:", rg.num_rows, "rows;", {rg.column(i).path_in_schema: round(rg.column(i).total_compressed_size / 1e6, 1) for i in range(rg.num_columns)})
