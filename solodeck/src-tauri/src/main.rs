#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::Value;
use solodeck_bridge::Bridge;
use std::sync::Mutex;
use tauri::{Manager, State};

#[tauri::command]
fn dispatch(
    command: String,
    payload: Value,
    state: State<'_, Mutex<Bridge>>,
) -> Result<Value, String> {
    state
        .lock()
        .map_err(|e| e.to_string())?
        .dispatch(&command, payload)
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let data = app.path().app_data_dir()?;
            app.manage(Mutex::new(Bridge::new(data.join("results-v1.tsv"))));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![dispatch])
        // The shared frontend handles CloseRequested and Exit identically.
        // It destroys the window only after the bridge confirms save/discard.
        .run(tauri::generate_context!())
        .expect("could not run SoloDeck");
}
