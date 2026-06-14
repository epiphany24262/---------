"""Execute notebook and save in place. Reports progress to log file."""
import nbformat, time, os, sys
os.environ['MPLBACKEND'] = 'Agg'
from nbconvert.preprocessors import ExecutePreprocessor
from pathlib import Path

NB_PATH = Path('D:/PyCharm/Quant/涨停板事件研报复现/notebooks/Limit_reproduction.ipynb')
LOG = Path('D:/PyCharm/Quant/涨停板事件研报复现/logs/nb_cell_progress.log')
LOG.parent.mkdir(parents=True, exist_ok=True)

# Clear old log
LOG.write_text('')

nb = nbformat.read(str(NB_PATH), as_version=4)
total = len([c for c in nb.cells if c.cell_type == 'code'])

class LoggingPreprocessor(ExecutePreprocessor):
    code_seen = 0

    def preprocess_cell(self, cell, resources, ci):
        if cell.cell_type != 'code':
            return cell, resources
        self.code_seen += 1
        line = cell.source.strip().split('\n')[0][:60]
        msg = f'{time.strftime("%H:%M:%S")} [{self.code_seen}/{total}] {line}'
        with open(str(LOG), 'a', encoding='utf-8') as f:
            f.write(msg + '\n')
            f.flush()
        t0 = time.time()
        try:
            r = super().preprocess_cell(cell, resources, ci)
            elapsed = time.time() - t0
            with open(str(LOG), 'a', encoding='utf-8') as f:
                f.write(f'  -> {elapsed:.1f}s OK\n')
                f.flush()
            return r
        except Exception as e:
            elapsed = time.time() - t0
            with open(str(LOG), 'a', encoding='utf-8') as f:
                f.write(f'  -> ERROR after {elapsed:.1f}s: {e}\n')
                f.flush()
            raise

ep = LoggingPreprocessor(timeout=1800, kernel_name='python3')
t_start = time.time()
ep.preprocess(nb, {'metadata': {'path': str(NB_PATH.parent)}})
total_time = time.time() - t_start

nbformat.write(nb, str(NB_PATH))

with open(str(LOG), 'a', encoding='utf-8') as f:
    f.write(f'\nALL CELLS OK in {total_time/60:.1f} min\n')

print(f'ALL CELLS OK in {total_time/60:.1f} min')
