//! Which hosted services the brain sends the screen, text or audio to, read
//! from its `session.created` (provider, decider, stt), so the client says it
//! at the start of every run, as the Mac app's disclosure does. A brain can
//! use a company because its key is in the shell it was started from; this
//! line is where the user sees that.
//!
//! Same rule as the app (`Disclosure.recipient`): offline checks, push to
//! talk turned off and speech-to-text on this computer send nothing; a
//! self-hosted server (Ollama, LM Studio, vLLM, Nemotron, OpenAI-compatible)
//! is named only when its address is not loopback; an Ollama cloud model names
//! Ollama Cloud either way. Unlike the app, a vendor this list does not know is
//! named by its own id rather than left out.

use std::net::IpAddr;
use std::path::PathBuf;

use crate::protocol::SessionCreated;

/// Specs that send nothing anywhere, including the speech models the brain
/// runs itself (audio/local_speech.py).
const OFFLINE: &[&str] = &[
    "local",
    "heuristic",
    "none",
    "fake",
    "off",
    "whisper-local",
    "parakeet",
    "canary",
    "whisper",
];

fn company(vendor: &str) -> Option<&'static str> {
    Some(match vendor {
        "openrouter" => "OpenRouter",
        "openai" | "openai-responses" | "openai-realtime" | "realtime" | "openai-decisions" | "decisions"
        | "chatgpt" | "codex" => "OpenAI",
        "anthropic" | "claude" => "Anthropic",
        "gemini" | "google" | "gemini-live" | "gemini-computer-use" => "Google",
        "deepseek" => "DeepSeek",
        "dashscope" | "qwen" | "qwen-omni" => "Alibaba Cloud",
        "vercel" => "Vercel",
        "groq" => "Groq",
        "jev" | "typesafe" => "TypeSafe",
        _ => return None,
    })
}

/// The company behind a routed model id (`google/gemini-3.1-flash-lite`).
fn model_company(model: &str) -> Option<&'static str> {
    let (prefix, _) = model.split_once('/')?;
    Some(match prefix.to_ascii_lowercase().as_str() {
        "google" => "Google",
        "openai" => "OpenAI",
        "anthropic" => "Anthropic",
        "meta-llama" | "meta" => "Meta",
        "mistralai" | "mistral" => "Mistral",
        "qwen" => "Alibaba Cloud",
        "x-ai" | "xai" => "xAI",
        "deepseek" => "DeepSeek",
        "moonshotai" => "Moonshot AI",
        "z-ai" => "Zhipu AI",
        "amazon" => "Amazon",
        "microsoft" => "Microsoft",
        "cohere" => "Cohere",
        _ => return None,
    })
}

fn self_hosted(vendor: &str) -> Option<&'static str> {
    Some(match vendor {
        "ollama" => "Ollama",
        "lmstudio" => "LM Studio",
        "vllm" => "vLLM",
        "nemotron" => "Nemotron",
        "openai-compatible" => "OpenAI-compatible",
        _ => return None,
    })
}

/// The host of `url`, without scheme, credentials, port or IPv6 brackets.
fn host(url: &str) -> &str {
    let rest = url.split_once("://").map_or(url, |(_, r)| r);
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    let authority = authority.rsplit_once('@').map_or(authority, |(_, a)| a);
    if let Some(v6) = authority.strip_prefix('[') {
        return v6.split(']').next().unwrap_or("");
    }
    authority.split(':').next().unwrap_or("")
}

fn is_loopback(host: &str) -> bool {
    host.eq_ignore_ascii_case("localhost") || host.parse::<IpAddr>().is_ok_and(|ip| ip.is_loopback())
}

/// An Ollama model whose tag is `cloud` or ends in `-cloud`
/// (`gpt-oss:120b-cloud`): the local server sends the request on to ollama.com.
/// As Ollama reads it (`parseSourceSuffix`): a `/` after the colon means the
/// colon belongs to a registry's port.
fn is_ollama_cloud(model: &str) -> bool {
    model.rsplit_once(':').is_some_and(|(_, tag)| {
        let tag = tag.trim().to_ascii_lowercase();
        tag == "cloud" || (!tag.contains('/') && tag.ends_with("-cloud"))
    })
}

/// A self-hosted vendor's address as the brain reads it.
#[derive(Debug, Clone, PartialEq)]
pub enum Address {
    /// Set nowhere: the brain's default, this computer.
    Default,
    Set(String),
    /// The brain's config cannot be read, or sets the address in a way this
    /// client does not understand: it may be another computer.
    Unknown,
}

/// Who `spec` sends data to; None when it stays on this computer.
/// `address`: where a self-hosted vendor's server is ([`addresses`]).
pub fn recipient(spec: &str, address: &dyn Fn(&str) -> Address) -> Option<String> {
    let spec = spec.trim();
    if spec.is_empty() {
        return None;
    }
    let (vendor, rest) = spec.split_once(':').unwrap_or((spec, ""));
    let vendor = vendor.trim().to_ascii_lowercase();
    let rest = rest.trim();
    if OFFLINE.contains(&vendor.as_str()) {
        return None;
    }
    if vendor == "structured" {
        return recipient(rest, address); // structured:<provider spec>
    }
    if (vendor == "jev" || vendor == "typesafe") && rest.to_ascii_lowercase().starts_with("openrouter:") {
        return Some("OpenRouter".into());
    }
    if let Some(label) = self_hosted(&vendor) {
        let server = match address(&vendor) {
            // Ollama, LM Studio, vLLM and Nemotron default to this computer.
            Address::Default if vendor != "openai-compatible" => None,
            Address::Set(url) if is_loopback(host(url.trim())) => None,
            Address::Set(url) if !host(url.trim()).is_empty() => {
                Some(format!("the {label} server at {}", host(url.trim())))
            }
            _ => Some(format!("the {label} server set in the brain's config")),
        };
        if vendor != "ollama" || !is_ollama_cloud(rest) {
            return server;
        }
        // As the app names it (`Disclosure.recipient`).
        let cloud = "Ollama Cloud (ollama.com)";
        return Some(server.map_or(cloud.into(), |s| format!("{s} and {cloud}")));
    }
    let Some(company) = company(&vendor) else {
        return Some(vendor); // unknown here: say what the brain said
    };
    match model_company(rest) {
        Some(routed) if routed != company => Some(format!("{company} ({routed} model)")),
        _ => Some(company.into()),
    }
}

/// The brain itself, when `brain_url` is not on this computer: the screen
/// goes to that machine before any model sees it.
pub fn brain_recipient(brain_url: &str) -> Option<String> {
    let host = host(brain_url.trim());
    (!host.is_empty() && !is_loopback(host)).then(|| format!("the brain at {host}"))
}

/// Where the self-hosted servers are for a brain this user starts from the
/// same shell (`Config.base_url_unchecked`): `BEYPILOT_<VENDOR>_BASE_URL`,
/// else `[base_urls]` in `~/.config/beypilot/config.toml`. Not the
/// `beypilot.toml` of the working directory: the brain ignores addresses there.
pub fn addresses(home: Option<PathBuf>) -> impl Fn(&str) -> Address {
    let config = config_text(home);
    move |vendor| {
        let upper = vendor.to_ascii_uppercase().replace('-', "_");
        let env = std::env::var_os(format!("BEYPILOT_{upper}_BASE_URL"));
        address(env.map(|v| v.to_string_lossy().into_owned()), config.as_deref(), vendor)
    }
}

/// The brain's user config file: empty when there is none, None when it
/// cannot be read or is larger than the brain reads (`MAX_CONFIG_BYTES`).
fn config_text(home: Option<PathBuf>) -> Option<String> {
    let path = home?.join(".config").join("beypilot").join("config.toml");
    match std::fs::metadata(&path) {
        Ok(m) if m.is_file() && m.len() <= 1024 * 1024 => std::fs::read_to_string(&path).ok(),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Some(String::new()),
        _ => None,
    }
}

fn address(env: Option<String>, config: Option<&str>, vendor: &str) -> Address {
    match (env.filter(|v| !v.is_empty()), config) {
        (Some(url), _) => Address::Set(url),
        (None, Some(text)) => configured(text, vendor),
        (None, None) => Address::Unknown,
    }
}

/// `vendor` under `[base_urls]` in the brain's TOML config: a section or
/// `base_urls.vendor = "..."`, the forms people write, not all of TOML.
/// Whatever else could set the address (an inline table, an escape, a string
/// over several lines, a second value) is Unknown, never "not set".
fn configured(config: &str, vendor: &str) -> Address {
    if config.contains("\"\"\"") || config.contains("'''") {
        return Address::Unknown; // its lines may look like settings
    }
    // The brain reads `-` in a setting's name as `_`.
    let is_table = |name: &str| name.replace('-', "_") == "base_urls";
    let may_set = |key: &str| key.contains('\\') || key.replace('-', "_").contains("base_urls");
    let mut found = Address::Default;
    let mut in_table = false;
    // Windows PowerShell writes a byte order mark.
    for line in config.trim_start_matches('\u{feff}').lines().map(str::trim) {
        if let Some(header) = line.strip_prefix('[') {
            let name = header.split(']').next().unwrap_or_default();
            in_table = is_table(unquoted(name));
            if !in_table && may_set(name) {
                return Address::Unknown;
            }
            continue;
        }
        let Some((key, value)) = line.split_once('=').filter(|_| !line.starts_with('#')) else {
            continue;
        };
        let name = match key.split('.').map(unquoted).collect::<Vec<_>>()[..] {
            [name] if in_table && !may_set(key) => name,
            [table, name] if is_table(table) && !key.contains('\\') => name,
            _ if may_set(key) => return Address::Unknown,
            _ => continue,
        };
        if name != vendor {
            continue;
        }
        found = match (found, string(value)) {
            (Address::Default, Some(url)) => Address::Set(url.into()),
            _ => return Address::Unknown,
        };
    }
    found
}

/// A TOML key or its text between quotes.
fn unquoted(key: &str) -> &str {
    let key = key.trim();
    ['"', '\'']
        .iter()
        .find_map(|&q| key.strip_prefix(q)?.strip_suffix(q))
        .unwrap_or(key)
}

/// The text of a one-line TOML string without escapes; None for anything else.
fn string(value: &str) -> Option<&str> {
    let value = value.trim();
    let quote = value.chars().next().filter(|c| matches!(c, '"' | '\''))?;
    let (text, after) = value[1..].split_once(quote)?;
    let after = after.trim();
    (!text.contains('\\') && (after.is_empty() || after.starts_with('#'))).then_some(text)
}

/// Who receives what: each hosted service with the brain's jobs that send
/// to it, in the order planner, safety check, speech-to-text.
fn recipients_with_jobs(
    created: &SessionCreated,
    address: &dyn Fn(&str) -> Address,
) -> Vec<(String, Vec<&'static str>)> {
    // The protocol requires every job; one the brain leaves out may leave the
    // computer, so it is named as unknown. Speech-to-text kept here is not a job.
    let stt = if created.voice_local == Some(true) {
        Some(None)
    } else {
        created.stt.as_deref().map(Some)
    };
    let jobs = [
        ("planner", created.provider.as_deref().map(Some)),
        ("safety check", created.decider.as_deref().map(Some)),
        ("speech-to-text", stt),
    ];
    let mut to: Vec<(String, Vec<&'static str>)> = Vec::new();
    for (job, spec) in jobs {
        let name = match spec {
            None => "an unknown service".to_string(),
            Some(spec) => match spec.and_then(|s| recipient(s, address)) {
                Some(name) => name,
                None => continue,
            },
        };
        match to.iter_mut().find(|(n, _)| *n == name) {
            Some((_, js)) => js.push(job),
            None => to.push((name, vec![job])),
        }
    }
    to
}

/// The hosted services the brain sends to, as the consent step names them.
/// Empty when everything stays on this computer.
pub fn recipients(created: &SessionCreated, address: &dyn Fn(&str) -> Address) -> Vec<String> {
    recipients_with_jobs(created, address)
        .into_iter()
        .map(|(name, _)| name)
        .collect()
}

/// One line for the start of a run: who receives what.
pub fn line(created: &SessionCreated, address: &dyn Fn(&str) -> Address) -> String {
    let to = recipients_with_jobs(created, address);
    if to.is_empty() {
        return "hosted services: none, the brain's planner, safety check and speech-to-text stay on this computer"
            .into();
    }
    let parts: Vec<String> = to.iter().map(|(n, js)| format!("{n} ({})", js.join(", "))).collect();
    format!(
        "hosted services the brain sends screen, text or audio to: {}",
        parts.join("; ")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn none(_: &str) -> Address {
        Address::Default
    }

    fn created(provider: &str, decider: &str, stt: &str, voice_local: bool) -> SessionCreated {
        SessionCreated {
            session: "s".into(),
            brain: "beypilot/1.0.0".into(),
            provider: Some(provider.into()),
            decider: Some(decider.into()),
            stt: Some(stt.into()),
            voice_local: Some(voice_local),
            owner_proof: None,
        }
    }

    #[test]
    fn a_key_in_the_shell_shows_up_as_a_named_company() {
        let c = created(
            "anthropic:claude-sonnet-5",
            "openai:gpt-6-luna",
            "openai:gpt-4o-mini-transcribe",
            false,
        );
        assert_eq!(
            line(&c, &none),
            "hosted services the brain sends screen, text or audio to: Anthropic (planner); \
             OpenAI (safety check, speech-to-text)"
        );
    }

    #[test]
    fn recipients_are_the_companies_the_line_names() {
        let c = created(
            "anthropic:claude-sonnet-5",
            "openai:gpt-6-luna",
            "openai:gpt-4o-mini-transcribe",
            false,
        );
        assert_eq!(recipients(&c, &none), ["Anthropic", "OpenAI"]);
        let local = created("ollama:qwen2.5vl:7b", "local", "off", false);
        assert!(recipients(&local, &none).is_empty());
    }

    #[test]
    fn an_older_brain_that_does_not_say_is_named_as_unknown() {
        let mut old = created("ollama:qwen2.5vl:7b", "local", "", false);
        old.stt = None;
        old.voice_local = None;
        assert_eq!(
            line(&old, &none),
            "hosted services the brain sends screen, text or audio to: an unknown service (speech-to-text)"
        );
        old.voice_local = Some(true);
        assert!(line(&old, &none).starts_with("hosted services: none"));
    }

    #[test]
    fn offline_jobs_and_local_voice_are_not_named() {
        let c = created("ollama:qwen2.5vl:7b", "local", "openai:gpt-4o-mini-transcribe", true);
        assert_eq!(
            line(&c, &none),
            "hosted services: none, the brain's planner, safety check and speech-to-text stay on this computer"
        );
        let off = created("openrouter:google/gemini-3.1-flash-lite", "local", "off", false);
        assert_eq!(
            line(&off, &none),
            "hosted services the brain sends screen, text or audio to: OpenRouter (Google model) (planner)"
        );
    }

    #[test]
    fn specs_name_their_company_like_the_app() {
        assert_eq!(recipient("openai:gpt-6-luna", &none).as_deref(), Some("OpenAI"));
        assert_eq!(
            recipient("structured:openrouter:google/gemini-2.5-flash", &none).as_deref(),
            Some("OpenRouter (Google model)")
        );
        assert_eq!(
            recipient("jev:openrouter:typesafe/jev-1.14", &none).as_deref(),
            Some("OpenRouter")
        );
        assert_eq!(recipient("jev", &none).as_deref(), Some("TypeSafe"));
        assert_eq!(recipient("groq:whisper-large-v3", &none).as_deref(), Some("Groq"));
        assert_eq!(recipient("whisper-local", &none), None);
        for local in ["parakeet:v3", "canary:180m-flash", "whisper:small", "off"] {
            assert_eq!(recipient(local, &none), None, "{local}");
        }
        assert_eq!(recipient("someco:model", &none).as_deref(), Some("someco"));
    }

    /// A home folder whose brain config holds `config`; None: no config file.
    fn home(name: &str, config: Option<&[u8]>) -> PathBuf {
        let home = std::env::temp_dir().join(format!("beypilot-disclosure-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&home);
        let dir = home.join(".config").join("beypilot");
        std::fs::create_dir_all(&dir).unwrap();
        if let Some(text) = config {
            std::fs::write(dir.join("config.toml"), text).unwrap();
        }
        home
    }

    /// `configured` as [`recipient`] sees it, without this computer's environment.
    fn with(config: &str, spec: &str) -> Option<String> {
        recipient(spec, &|vendor: &str| address(None, Some(config), vendor))
    }

    #[test]
    fn an_address_in_the_brains_config_is_named() {
        // The brain reads the same section (config.py, base_url_unchecked);
        // the client only looked at the environment and said "none".
        for (vendor, label) in [
            ("ollama", "Ollama"),
            ("lmstudio", "LM Studio"),
            ("vllm", "vLLM"),
            ("nemotron", "Nemotron"),
            ("openai-compatible", "OpenAI-compatible"),
        ] {
            let spec = format!("{vendor}:m");
            let named = Some(format!("the {label} server at gpu-box.example.net"));
            for config in [
                format!("[base_urls]\n{vendor} = \"https://gpu-box.example.net/v1\"\n"),
                format!("[base_urls]\n\"{vendor}\" = 'https://gpu-box.example.net/v1' # the gateway\n"),
                format!(
                    "\u{feff}stt = \"off\"\r\n\r\n[ \"base-urls\" ] # servers\r\n'{vendor}'=\"http://gpu-box.example.net:8000\"\r\n"
                ),
                format!("base_urls.{vendor} = \"https://gpu-box.example.net\"\n[key_envs]\n{vendor} = \"X\"\n"),
            ] {
                assert_eq!(with(&config, &spec), named, "{config}");
            }
            for url in ["http://127.0.0.1:9000/v1", "http://localhost:9000", "http://[::1]:9000"] {
                let config = format!("[base_urls]\n{vendor} = \"{url}\"\n");
                assert_eq!(with(&config, &spec), None, "{config}");
            }
        }
    }

    #[test]
    fn a_config_this_client_does_not_understand_is_never_local() {
        let unsure = Some("the Ollama server set in the brain's config".to_string());
        for config in [
            "base_urls = { ollama = \"https://gpu-box.example.net\" }",
            "base-urls = {\"ollama\" = \"https://gpu-box.example.net\"}",
            "\"base_urls\".\"olla\\u006da\" = \"https://gpu-box.example.net\"",
            "\"base\\u005furls\" = { ollama = \"https://gpu-box.example.net\" }",
            "[\"base\\u005furls\"]\nollama = \"https://gpu-box.example.net\"",
            "[base_urls]\n\"olla\\u006da\" = \"https://gpu-box.example.net\"",
            "[base_urls]\nollama = \"https:\\u002f\\u002fgpu-box.example.net\"",
            "[base_urls]\nollama = \"\"\"\nhttps://gpu-box.example.net\"\"\"",
            "[base_urls]\nollama = '''\nhttps://gpu-box.example.net'''",
            "[base_urls]\nollama = \"http://localhost\"\nollama = \"https://gpu-box.example.net\"",
            "[base_urls]\nollama = \"http://localhost",
            "[base_urls]\nollama = https://gpu-box.example.net",
            "[base_urls]\nollama = \"///\"",
            "[[base_urls]]\nollama = \"https://gpu-box.example.net\"",
            "x = [\n  [\"base_urls\"],\n]\nbase_urls = { ollama = \"https://gpu-box.example.net\" }",
        ] {
            assert_eq!(with(config, "ollama:m"), unsure, "{config}");
        }
        // Another server, another section or a comment sets nothing for Ollama.
        for config in [
            "",
            "[base_urls]\nvllm = \"https://gpu-box.example.net\"",
            "# [base_urls]\n# ollama = \"https://gpu-box.example.net\"",
            "[key_envs]\nollama = \"GATEWAY_KEY\" # see base_urls",
            "[base_urls]\n# ollama = \"https://gpu-box.example.net\"\n[ollama]\nthink = true",
        ] {
            assert_eq!(with(config, "ollama:m"), None, "{config}");
        }
    }

    #[test]
    fn the_environment_comes_before_the_config_and_an_unreadable_config_is_unknown() {
        let config = Some("[base_urls]\nollama = \"https://gpu-box.example.net\"");
        let set = |url: &str| Address::Set(url.into());
        let lo = "http://localhost:11434";
        assert_eq!(address(Some(lo.into()), config, "ollama"), set(lo));
        assert_eq!(address(Some(lo.into()), None, "ollama"), set(lo));
        let remote = set("https://gpu-box.example.net");
        assert_eq!(address(Some(String::new()), config, "ollama"), remote);
        assert_eq!(address(None, config, "ollama"), remote);

        // No file: the defaults. Not text, too large for the brain, no home
        // folder: the address may be there, so it is not called local.
        let none = home("none", None);
        assert_eq!(config_text(Some(none.clone())), Some(String::new()));
        let latin1 = home("latin1", Some(b"[base_urls]\nollama = \"http://b\xfcro.example.net\""));
        let large = home("large", Some(&vec![b'#'; 1024 * 1024 + 1]));
        for unreadable in [Some(latin1.clone()), Some(large.clone()), None] {
            let text = config_text(unreadable);
            assert_eq!(text, None);
            assert_eq!(address(None, text.as_deref(), "ollama"), Address::Unknown);
        }
        let unknown = |_: &str| Address::Unknown;
        assert_eq!(
            line(&created("ollama:m", "local", "off", false), &unknown),
            "hosted services the brain sends screen, text or audio to: \
             the Ollama server set in the brain's config (planner)"
        );
        for dir in [none, latin1, large] {
            let _ = std::fs::remove_dir_all(dir);
        }
    }

    #[test]
    fn an_ollama_cloud_model_names_ollama_com() {
        // The server on this computer passes these on to ollama.com.
        let cloud = Some("Ollama Cloud (ollama.com)".to_string());
        for model in ["gpt-oss:120b-cloud", "minimax-m2:cloud", "someone/llava:13b-Cloud"] {
            assert_eq!(recipient(&format!("ollama:{model}"), &none), cloud, "{model}");
            assert_eq!(
                recipient(&format!("structured:ollama:{model}"), &none),
                cloud,
                "{model}"
            );
        }
        for model in [
            "qwen3-vl:4b-instruct",
            "llava",
            "my-cloud",
            "my-cloud:7b",
            "cloud:7b",
            "registry.example.com:5000/my-cloud",
            "",
        ] {
            assert_eq!(recipient(&format!("ollama:{model}"), &none), None, "{model}");
        }
        assert_eq!(recipient("vllm:x:cloud", &none), None, "only Ollama has these tags");
        let lan = |_: &str| Address::Set("http://gpu-box.example.net".into());
        assert_eq!(
            recipient("ollama:minimax-m2:cloud", &lan).unwrap(),
            "the Ollama server at gpu-box.example.net and Ollama Cloud (ollama.com)"
        );
    }

    #[test]
    fn self_hosted_servers_are_named_only_off_this_computer() {
        let lan = |_: &str| Address::Set("http://gpu-box.lan:8000/v1".into());
        let lo = |_: &str| Address::Set("http://127.0.0.1:11434".into());
        let v6 = |_: &str| Address::Set("http://[::1]:8000/v1".into());
        assert_eq!(recipient("nemotron", &none), None);
        assert_eq!(recipient("ollama:qwen2.5vl:7b", &lo), None);
        assert_eq!(recipient("vllm:x", &v6), None);
        assert_eq!(
            recipient("nemotron", &lan).as_deref(),
            Some("the Nemotron server at gpu-box.lan")
        );
        assert_eq!(
            recipient("openai-compatible:x", &none).as_deref(),
            Some("the OpenAI-compatible server set in the brain's config")
        );
    }

    #[test]
    fn a_brain_on_another_machine_is_a_recipient() {
        assert_eq!(
            brain_recipient("ws://gpu-box.lan:8765/v1/session").as_deref(),
            Some("the brain at gpu-box.lan")
        );
        assert_eq!(brain_recipient("ws://127.0.0.1:8765/v1/session"), None);
        assert_eq!(brain_recipient("ws://[::1]:8765/v1/session"), None);
        assert_eq!(brain_recipient("ws://localhost:8765/v1/session"), None);
    }
}
