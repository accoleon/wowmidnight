#!/usr/bin/env python3
"""Nek'zali the Soulcoiler (JournalEncounter 2888): the client DB2 facts of every spell in the encounter's journal
sections. A thin call of `wowdb2 spell --encounter 2888`.
Usage: nekzali_spells.py [--dbc DIR] [--json] [SPELL_ID ...]"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WOWDB2 = os.path.join(ROOT, 'dev-tools', 'wowdb2', 'bin', 'wowdb2')

if __name__ == '__main__':
    argv = sys.argv[1:]
    head = []
    while argv and argv[0] in ('--dbc', '--json'):
        take = 2 if argv[0] == '--dbc' else 1
        head, argv = head + argv[:take], argv[take:]
    tail = argv if argv else ['--encounter', '2888']
    os.execv(WOWDB2, [WOWDB2, *head, 'spell', *tail])
