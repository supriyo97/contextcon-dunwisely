"""Tests never call Crustdata, AgentMail, or a model."""

import os

os.environ["DATA_MODE"] = "saved"
os.environ["MAIL_MODE"] = "fake"
