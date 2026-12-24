#!/usr/bin/env python

import re
import sys
import os
import webbrowser
import json

def generate(data, generated_path):
    path = os.path.dirname(__file__)
    template_path = os.path.join(path, 'replay.html.template')
    with open(template_path, 'r') as template:
        content = template.read()

    # The page loads its scripts and images relative to itself, so it needs
    # the visualizer folder's path as seen from the page's own folder.
    path1 = os.path.realpath(__file__)
    path2 = os.path.realpath(generated_path)
    mod_path = os.path.relpath(os.path.dirname(path1), os.path.dirname(path2))
    mod_path = mod_path.replace('\\', '/')
    if mod_path and not mod_path.endswith('/'):
        mod_path += '/'

    quote_re = re.compile("'")
    newline_re = re.compile(r"\s", re.MULTILINE)
    insert_re = re.compile(r"## REPLAY PLACEHOLDER ##")
    path_re = re.compile(r"## PATH PLACEHOLDER ##")
    
    try:
        json.loads(data)
        data = quote_re.sub(r"\\\\'", data)
        data = newline_re.sub("", data)
    except ValueError:
        data = data.replace('\n', '\\\\n')

    content = path_re.sub(mod_path, content)
    content = insert_re.sub(data, content)   
       
    with open(generated_path, 'w') as output:
        output.write(content)

def launch(filename=None, nolaunch=False, generated_path=None):
    if generated_path == None:
        generated_path = 'replay.html'
    if filename == None:
        data = sys.stdin.read()
        generated_path = os.path.realpath(os.path.join(os.path.dirname(__file__)
                                                       , generated_path))
    else:
        with open(filename, 'r') as f:
            data = f.read()
        generated_path = os.path.join(os.path.split(filename)[0], generated_path)

    generate(data, generated_path)

    # open the page in the browser
    if not nolaunch:
        webbrowser.open('file://'+os.path.realpath(generated_path))    

if __name__ == "__main__":
    nolaunch = False
    filename = None
    
    for arg in sys.argv[1:]:
        if arg == '--nolaunch':
            nolaunch = True
        elif not arg.startswith('--'):
            filename = arg
    
    launch(filename=filename, nolaunch=nolaunch)
