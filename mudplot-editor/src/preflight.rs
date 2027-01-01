use super::{AppState, Session, WebError, fragment, lock};
use axum::extract::{Form, State as App};
use axum::response::{IntoResponse, Response};
use serde::Deserialize;

#[derive(Default)]
pub(super) struct State {
    pub report: Option<Report>,
    pub generation: u64,
}

#[derive(Deserialize)]
pub(super) struct Report {
    pub ok: bool,
    pub issues: Vec<Issue>,
    pub measurements: Option<serde_json::Value>,
}

impl Report {
    pub fn decode(success: bool, bytes: &[u8]) -> Result<Self, String> {
        let report: Self =
            serde_json::from_slice(bytes).map_err(|e| format!("invalid JSON lint report: {e}"))?;
        if success != report.ok {
            return Err("lint exit status disagrees with report.ok".into());
        }
        Ok(report)
    }
}

#[derive(Deserialize)]
pub(super) struct Issue {
    pub level: String,
    pub code: String,
    pub message: String,
    pub suggestion: String,
    pub panel: Option<usize>,
    pub layer: Option<usize>,
    pub group: Option<String>,
    pub legend_entry: Option<usize>,
    pub measured: Option<bool>,
}

impl Issue {
    pub fn at_layer(&self, index: &usize) -> bool {
        self.layer == Some(*index)
    }

    pub fn not_measured(&self) -> bool {
        self.measured == Some(false)
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct RunForm {
    revision: String,
    #[serde(default)]
    bib: String,
}

pub(super) async fn run(
    App(state): App<AppState>,
    Form(form): Form<RunForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    if session.token() != form.revision {
        session.error = Some("Figure changed. Run preflight on the current figure.".into());
    } else {
        // The bridge runs under the same revision lock as apply/open/undo.
        // Only the report survives this request, never the supplied bibliography.
        session.preflight.generation += 1;
        match state.bridge.preflight(&session.spec, &form.bib) {
            Ok(report) => {
                session.preflight.report = Some(report);
                session.error = None;
            }
            Err(error) => {
                session.preflight.report = None;
                session.error = Some(format!("Preflight could not produce a report: {error}"));
            }
        }
    }
    fragment(&session, &state.controls)
}

#[derive(Deserialize)]
pub(super) struct Location {
    revision: String,
    generation: u64,
    issue: usize,
}

impl Location {
    pub fn resolve<'a>(&self, session: &'a Session) -> Option<&'a Issue> {
        if self.revision != session.token() || self.generation != session.preflight.generation {
            return None;
        }
        let issue = session.preflight.report.as_ref()?.issues.get(self.issue)?;
        let panel = issue.panel?;
        session.layouts.get(panel)?;
        if let Some(layer) = issue.layer {
            session
                .spec
                .fields
                .get("panels")?
                .get(panel)?
                .get("layers")?
                .get(layer)?;
        }
        Some(issue)
    }
}

pub(super) async fn locate(
    App(state): App<AppState>,
    Form(location): Form<Location>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    let Some(panel) = location.resolve(&session).and_then(|issue| issue.panel) else {
        session.error = Some("Finding is no longer current. Run preflight again.".into());
        return fragment(&session, &state.controls);
    };
    if panel != session.active_panel {
        session.active_panel = panel;
        session.revision += 1;
    }
    session.error = None;
    // Native navigation reveals and focuses the real form, without racing the
    // shared fragment handler's normal focus, scroll and disclosure restoration.
    let href = format!(
        "/?revision={}&generation={}&issue={}#preflight-target",
        location.revision, location.generation, location.issue
    );
    Ok([("HX-Redirect", href)].into_response())
}

#[cfg(test)]
mod tests {
    use super::*;
    use askama::Template;

    #[test]
    fn report_parse_failure_and_failed_checks_are_distinct() {
        assert!(Report::decode(false, b"Traceback").is_err());
        assert!(Report::decode(true, br#"{"ok":true}"#).is_err());
        assert!(Report::decode(false, br#"{"ok":true,"issues":[]}"#).is_err());
        let errors = br#"{"ok":false,"issues":[{"code":"test","level":"error","message":"bad","suggestion":"repair"}]}"#;
        assert_eq!(
            Report::decode(false, errors).unwrap().issues[0].message,
            "bad"
        );
        assert!(Report::decode(true, errors).is_err());
    }

    #[test]
    fn unavailable_measurement_is_not_presented_as_a_success() {
        #[derive(Template)]
        #[template(path = "preflight.html")]
        struct View {
            preflight: State,
            revision: u64,
        }
        let bytes = br#"{"ok":true,"issues":[{"code":"contrast","level":"ok","message":"Unavailable","suggestion":"","measured":false}]}"#;
        let html = View {
            preflight: State {
                report: Some(Report::decode(true, bytes).unwrap()),
                generation: 1,
            },
            revision: 1,
        }
        .render()
        .unwrap();
        assert!(html.contains("Not measured · contrast"));
        assert!(!html.contains("ok · contrast"));
    }
}
