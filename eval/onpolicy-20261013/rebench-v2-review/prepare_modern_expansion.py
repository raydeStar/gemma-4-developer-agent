"""Add two modern Python cohorts while existing CPU controls continue."""
import prepare_light_expansion as stage

stage.DEPS = {
    'litestar-org/polyfactory': 'Faker==37.1.0\nmsgspec==0.19.0\nSQLAlchemy==2.0.40\nattrs==25.3.0\npytest-asyncio==0.26.0\npytest-cov==6.1.1\nhypothesis==6.131.9\nbeanie==1.29.0\nodmantic==1.0.2\nmotor==3.7.0',
    'sdv-dev/RDT': 'numpy==1.26.4\npandas==2.2.3\nscipy==1.14.1\nscikit-learn==1.5.2\nFaker==37.1.0\npsutil==7.0.0\npytest-cov==6.1.1\npytest-runner==6.0.1\nmock==5.2.0\ninvoke==2.2.0\ntomli==2.2.1\nrundoc==0.4.3',
}
stage.main('expansion-modern-20261013')
