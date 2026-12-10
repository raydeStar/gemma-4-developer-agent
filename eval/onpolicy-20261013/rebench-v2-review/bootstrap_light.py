"""Use modern license metadata support only for the newly frozen six CPU environments."""
import sys
import bootstrap

bootstrap.COMMON['setuptools'] = '80.9.0'
sys.argv = [sys.argv[0], 'wtforms', 'pypika', 'holidays', 'docformatter', 'tqdm', 'pyfakefs']
bootstrap.main()
