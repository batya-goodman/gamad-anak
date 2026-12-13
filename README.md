# gamad-anak
A Secret Santa style gift exchange website: 
each player secretly draws another player to buy a gift for or write a note to. 


## Live site
https://gamadanak.pythonanywhere.com

## Features
- Create a game and draw names instantly
- Join with a link or a game code
- Each player sees only their own match
- Personal codes are stored as hashes
- Share the invite via WhatsApp

## How the draw works
Players are shuffled, and each one gives to the next in the circle,
so no one can draw themselves.

## Built with
Python (Flask), SQLite, HTML/CSS, JavaScript

## Run locally
```
pip install flask
python gamad_anak.py
```
