#!/usr/bin/env python
"""Punto de entrada de los comandos de Django."""

import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "carriel.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
