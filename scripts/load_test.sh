#!/bin/bash
set -e

cd client
pip install -r requirements.txt
python load_test.py
