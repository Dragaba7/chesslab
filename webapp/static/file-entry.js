"use strict";

// Opening the source HTML cannot start native engines. Use the running local app.
if (window.location.protocol === "file:") {
  window.location.replace("http://127.0.0.1:8765/");
}
