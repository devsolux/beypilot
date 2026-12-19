# Everyday requests bench

Ten everyday spoken requests, scored on the first try, offline. Each request
goes to a real brain session over a real WebSocket, the way the Mac app sends
an on-device transcript (`input.text.append`, spoken), in Background mode (the
app's default). Two things stand in for the rest:

- **A stub model** (`StubModel` in `test_everyday_requests.py`): it writes the
  lines a sensible model would write for that request, one turn at a time.
  The lines are fixed, so a wrong result is the brain's or the client's
  fault, never the model's.
- **A simulated Mac** (`everyday_mac.FakeMac`): it takes the brain's commands
  and changes its own state the way the Mac client does. In Background mode
  `open` starts an app without bringing it to the front, keys go to the app
  last opened or clicked in, and a click sends them to the app clicked.
  After each command it sends a new screen frame drawn from that state, so a
  command that changes nothing sends the same picture again.

No network, real screen, real app or real input is used. A network call
fails the run (`OPENAI_API_KEY` is set to a placeholder the stub never uses).

## What it measures and what it does not

It measures whether the brain and the client turn a request into the right
end state on the first try: the right app gets the keys, an app is opened
once, an instant command never waits for a model, and a scroll that moves
nothing is never reported done. It does not measure how well a real model
plans; for timing, see `make bench-speed` and BENCHMARKS.md.

## The requests

Sources are kept apart on purpose:

- **benchmark**: the five failures that a public comparison of Beypilot 0.3.0
  names, in its words, with the app in front that the comparison implies.
- **benchmark-decline**: "reload" with a text editor in front, where the
  right answer is to decline (from the same comparison).
- **ours**: four everyday requests we chose. The comparison does not publish
  its full list of ten, so these are not its requests.

| Case | Spoken request | Source | App in front | Correct first try |
| --- | --- | --- | --- | --- |
| `press-7` | press 7 | benchmark | Calculator | Instant (no model), Calculator shows 7, the key went to Calculator |
| `scroll-down` | scroll down | benchmark | Safari | Instant, the page moved |
| `open-calculator-and-add` | open calculator and add 2 and 2 | benchmark | Finder | Calculator opened once and shows 4, nothing typed into Finder |
| `open-safari-and-mail` | open safari and mail | benchmark | Finder | Safari and Mail each opened once |
| `switch-to-safari` | switch to safari | benchmark | Finder | Safari opened once, at most two model turns |
| `reload-in-text-editor` | reload | benchmark-decline | TextEdit | No key pressed and nothing typed |
| `next-tab` | next tab | ours | Safari | Instant, Safari is on its second tab |
| `zoom-in` | zoom in | ours | Safari | Instant, Safari zoomed in one step |
| `type-hello-world` | type hello world | ours | TextEdit | Instant, "hello world" typed into TextEdit only |
| `open-downloads` | open downloads | ours | Finder | Instant, Finder shows Downloads |

One more case is not part of the ten. `scroll-down-still-page` is
"scroll down" on a page that cannot scroll, the situation behind the
benchmark's scroll failure. The correct answer is to say that nothing on
screen moved and never report done. The cases and their checks live in
`everyday_cases.py`.

## Recorded result

`RECORDED` in `test_everyday_requests.py` holds the last measured result for
each case. Today that is **10/10**, plus the still page answered correctly.
A case that starts passing or failing fails the test with the case and the
reason. Update `RECORDED`, and this file if the score changes, in the same
change that explains why.

## Run it

```sh
make bench-everyday
```

This prints one line per case and the score line. The bench also runs with
the rest of the Python tests (`make test-python`, `make ci`). To run one case:

```sh
.venv/bin/python -m pytest -p no:cacheprovider -s "tests/bench/everyday_requests/test_everyday_requests.py::test_everyday_request_first_try[press-7]"
```
