"""Run the new frozen CPU cohorts once under their corrected isolated parents."""
import run_light_controls as runner

runner.SOURCE = runner.HERE / 'source/expansion-modern-20261013'
runner.main('modern-process.json')
