#!/usr/bin/env python3
"""Has Fusion run rocket.py, which builds the parts of the rocket and exports them to build/.

    python3 case/build.py                   everything, and rocket.step, for other CAD programs
    python3 case/build.py hull fin_left     just these parts, which is quicker

Fusion has to be open on this Mac with its MCP server switched on. Nothing leaves the Mac, and nothing is saved
in Fusion. Next comes `uv run case/make.py`, which checks the parts and writes the files to print.
"""
import json
import os
import shutil
import sys
import urllib.error
import urllib.request

import rocket

FUSION = 'http://127.0.0.1:27182/mcp'
HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, 'build')
RUN = '''
def run(_context):
    for name, part in make(%r, %r):
        bodies = [part.c.bRepBodies.item(i) for i in range(part.c.bRepBodies.count)]
        print('  %%-20s' %% name, ', '.join('%%.2f cm3' %% b.volume + ('' if b.isSolid else ', NOT SOLID') for b in bodies))
'''


class Fusion:
    """As much of the protocol as it takes to have Fusion run a script."""

    def __init__(self):
        self.session, self.count = None, 0
        self.ask('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'local-script', 'version': '1'}})
        self.post({'jsonrpc': '2.0', 'method': 'notifications/initialized', 'params': {}})

    def post(self, message):
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if self.session:
            headers['Mcp-Session-Id'] = self.session
        with urllib.request.urlopen(urllib.request.Request(FUSION, json.dumps(message).encode(), headers), timeout=600) as r:
            self.session = r.headers.get('Mcp-Session-Id') or self.session
            text = r.read().decode()
            if 'event-stream' not in r.headers.get('Content-Type', ''):
                return [json.loads(text)] if text.strip() else []
        return [json.loads(line[5:]) for line in text.splitlines() if line.startswith('data:') and line[5:].strip()]

    def ask(self, method, params):
        self.count += 1
        for answer in self.post({'jsonrpc': '2.0', 'id': self.count, 'method': method, 'params': params}):
            if answer.get('id') == self.count:
                if 'error' in answer:
                    sys.exit('Fusion refused: %s' % answer['error'].get('message', answer['error']))
                return answer['result']
        sys.exit('Fusion did not answer.')

    def run(self, script):
        """Returns whether it went well, and what it printed."""
        answer = self.ask('tools/call', {'name': 'fusion_mcp_execute', 'arguments': {'featureType': 'script', 'object': {'script': script, 'readOnly': False}}})
        text = ''.join(part.get('text', '') for part in answer['content'])
        try:
            result = json.loads(text)
        except ValueError:
            return False, text
        return result.get('success', False), result.get('message') or result.get('error') or text


def main():
    wanted, known = tuple(sys.argv[1:]), [f.__name__ for _, f in rocket.PARTS]
    if not set(wanted) <= set(known):
        sys.exit('The parts are called: ' + ', '.join(known))
    with open(os.path.join(HERE, 'rocket.py')) as f:
        script = f.read() + RUN % (BUILD, wanted)
    try:
        well, said = Fusion().run(script)
    except (urllib.error.URLError, OSError) as problem:
        sys.exit('Cannot reach Fusion (%s). Is it open, and its MCP server switched on?' % getattr(problem, 'reason', problem))
    print(said.rstrip())
    if not well or 'NOT SOLID' in said:
        sys.exit('That did not work; nothing to print from this.')
    if not wanted:
        shutil.copy(os.path.join(BUILD, 'rocket.step'), HERE)
    print('Next: uv run case/make.py')


if __name__ == '__main__':
    main()
