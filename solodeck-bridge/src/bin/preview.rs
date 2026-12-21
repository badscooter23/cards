//! Local adapter for the desktop game and browser preview: one JSON command per stdin line, one result on stdout.
use serde_json::{json, Value};
use solodeck_bridge::Bridge;
use std::io::{self, BufRead, Write};

fn main() -> io::Result<()> {
    let path = std::env::args().nth(1).expect("provide a stats path");
    let mut bridge = Bridge::new(path);
    let stdout = io::stdout();
    let mut output = stdout.lock();
    for line in io::stdin().lock().lines() {
        let line = line?;
        let result = match serde_json::from_str::<Value>(&line) {
            Ok(value) => match value["command"].as_str() {
                Some("close") => bridge.close().map(|_| json!(null)),
                Some(command) => bridge.dispatch(command, value["payload"].clone()),
                None => Err("missing command".into()),
            },
            Err(error) => Err(error.to_string()),
        };
        let response = match result {
            Ok(value) => json!({"ok":true,"value":value}),
            Err(error) => json!({"ok":false,"error":error}),
        };
        writeln!(output, "{response}")?;
        output.flush()?;
    }
    bridge
        .suspend()
        .map_err(|error| io::Error::new(io::ErrorKind::Other, error))
}
