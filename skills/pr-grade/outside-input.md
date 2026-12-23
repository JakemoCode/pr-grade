## 11. The outside-input lens

A read-first grade runs this one lens beside its provers on every change that touches code. One that reads and forwards nothing from outside closes in a line.

### L17. Outside input

Name every value the change reads from outside the trust boundary, or newly passes along: a request header, parameter, body, or cookie; a URL or a file that a user or a feed supplies; a message from another origin; a setting an admin types. For each one, list every place it lands, in the diff and in what the diff calls:

- HTML, a script block, an attribute, or a template that marks its output raw or safe;
- a query, a shell command, a file path, `open`, or a URL fetch;
- a response header, a redirect, a `postMessage` target, or a cache key;
- a log line, or a stored record that another page renders later.

For each landing, name the line that encodes or validates the value for that context. Encoding for one context is not encoding for another: an HTML-escaped value is still unsafe inside a JavaScript string.

One sink found is not the walk finished. The same value usually lands in several places, and the one you proved is the one you were looking at. Close the lens with the count, as L4 does: `L17 (walked the callback URL to 2 sinks, each escaped at its line)`, or `L17 (no outside value read or forwarded)`.

A check on a value the client controls authenticates nothing: `Referer`, `Origin`, `Host`, `X-Forwarded-For`, a hidden field, a limit enforced only in the browser. Say what the check exists to refuse, then send the request with that value forged. When the change relaxes a protection on the strength of such a check (frame options, CORS, CSRF, a rate limit), the relaxation is the finding.
