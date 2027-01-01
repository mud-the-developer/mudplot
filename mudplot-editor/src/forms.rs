//! Everyday forms that the Python editor offers too.
//!
//! `mudplot._editor` owns their choices, wording and translation into actions,
//! so both editors say and do the same. Rust only draws them and passes them on.

use std::collections::BTreeMap;

use super::*;

#[derive(Deserialize)]
pub(super) struct FormData {
    choices: Choices,
    pub columns: Vec<String>,
    pub legend: Legend,
    pub shared_legend: Legend,
    pub tags: Tags,
    policy: String,
    pub series: Vec<Series>,
    pub layers: Vec<LayerFields>,
    pub dates: BTreeMap<String, DateAxis>,
    pub center: [String; 2],
    pub grid: [u32; 2],
    pub panels: Value,
}

#[derive(Deserialize)]
struct Choices {
    legend_locations: Vec<(String, String)>,
    shared_locations: Vec<(String, String)>,
    tag_styles: Vec<(String, String)>,
    tag_positions: Vec<(String, String)>,
    markers: Vec<(String, String)>,
    policies: Vec<(String, String)>,
    formats: Vec<String>,
}

#[derive(Deserialize)]
pub(super) struct Legend {
    pub show: bool,
    pub title: String,
    location: String,
    pub ncols: String,
    pub frame: bool,
    pub moved: bool,
}

#[derive(Deserialize)]
pub(super) struct Tags {
    style: String,
    position: String,
    pub bold: bool,
    /// Panels whose letter is set on the panel itself.
    pub own: String,
}

#[derive(Deserialize)]
pub(super) struct Series {
    pub name: String,
    pub key: String,
    pub color: String,
    pub marker: String,
    pub has_color: bool,
    pub has_marker: bool,
}

#[derive(Deserialize)]
pub(super) struct LayerFields {
    pub index: usize,
    pub identity: String,
    pub fields: Vec<LayerField>,
}

#[derive(Deserialize)]
pub(super) struct LayerField {
    pub name: String,
    pub label: String,
    pub kind: String,
    value: Value,
}

impl LayerField {
    pub fn text(&self) -> &str {
        self.value.as_str().unwrap_or_default()
    }

    pub fn checked(&self) -> bool {
        self.value.as_bool().unwrap_or(false)
    }
}

#[derive(Deserialize)]
pub(super) struct DateAxis {
    pub zone: String,
    pub limits: [String; 2],
}

pub(super) struct Choice<'a> {
    pub value: &'a str,
    pub label: &'a str,
    pub chosen: bool,
}

/// Options of one select; an unlisted current value stays selectable.
fn options<'a>(listed: &'a [(String, String)], current: &'a str) -> Vec<Choice<'a>> {
    let mut items: Vec<_> = listed
        .iter()
        .map(|(value, label)| Choice {
            value,
            label,
            chosen: value == current,
        })
        .collect();
    if !items.iter().any(|item| item.chosen) {
        items.push(Choice {
            value: current,
            label: current,
            chosen: true,
        });
    }
    items
}

impl FormData {
    pub fn from_layout(layout: Option<&Value>) -> Option<Self> {
        FormData::deserialize(layout?.get("form")?).ok()
    }

    pub fn locations(&self) -> Vec<Choice<'_>> {
        options(&self.choices.legend_locations, &self.legend.location)
    }

    pub fn shared_locations(&self) -> Vec<Choice<'_>> {
        options(&self.choices.shared_locations, &self.shared_legend.location)
    }

    pub fn tag_styles(&self) -> Vec<Choice<'_>> {
        options(&self.choices.tag_styles, &self.tags.style)
    }

    pub fn tag_positions(&self) -> Vec<Choice<'_>> {
        options(&self.choices.tag_positions, &self.tags.position)
    }

    pub fn markers<'a>(&'a self, current: &'a str) -> Vec<Choice<'a>> {
        options(&self.choices.markers, current)
    }

    pub fn policies(&self) -> Vec<Choice<'_>> {
        options(&self.choices.policies, &self.policy)
    }

    pub fn formats(&self) -> &[String] {
        &self.choices.formats
    }

    pub fn layer(&self, index: &usize) -> Option<&LayerFields> {
        self.layers
            .iter()
            .find(|layer| layer.index == *index && !layer.fields.is_empty())
    }
}

/// Example fields of the types that need more columns than x and y.
pub(super) fn layer_template(kind: &str) -> &'static str {
    match kind {
        "band" => r#"{"x":"x","y":"lower","y2":"upper"}"#,
        "errorbar" => r#"{"x":"x","y":"y","yerr":"error"}"#,
        _ => "",
    }
}

pub(super) async fn submit(
    State(state): State<AppState>,
    Form(fields): Form<BTreeMap<String, String>>,
) -> Result<Response, WebError> {
    mutate(&state, |session, bridge| {
        let revision = fields.get("revision").ok_or("the form has no revision")?;
        session.check_editor_revision(Some(revision))?;
        if let Some(panel) = fields.get("panel").and_then(|text| text.parse().ok()) {
            session.check_panel_form(Some(revision), panel)?;
        }
        session.submit(bridge, &fields)
    })
}
