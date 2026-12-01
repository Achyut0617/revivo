//! Plain-Rust side of the Revivo desktop app. Nothing here needs a web view, so every part is
//! unit-tested with `cargo test -p revivo-core`. The Tauri shell is a thin layer on top.

pub mod types;
pub mod config;
pub mod client;
pub mod jobs;
pub mod engine;
