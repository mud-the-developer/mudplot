use super::*;

pub(super) struct AxisControls {
    pub name: &'static str,
    pub label: String,
    pub scale: String,
    pub allow_new_scales: bool,
    pub lo: String,
    pub hi: String,
    /// Clock of a date axis, whose limits are then written as dates.
    pub date_zone: Option<String>,
}

impl AxisControls {
    pub(super) fn from_panel(
        panel: Option<&Map<String, Value>>,
        form: Option<&forms::FormData>,
    ) -> Vec<Self> {
        ["x", "y", "y2", "z"]
            .into_iter()
            .filter_map(|name| {
                let axis = panel
                    .and_then(|panel| panel.get(name))
                    .and_then(Value::as_object);
                if matches!(name, "y2" | "z") && axis.is_none() {
                    return None;
                }
                let date = form.and_then(|form| form.dates.get(name));
                let limits = axis.and_then(|a| a.get("limits")).and_then(Value::as_array);
                let limit = |index: usize| match date {
                    Some(date) => date.limits[index].clone(),
                    None => limits
                        .and_then(|v| v.get(index))
                        .map(Value::to_string)
                        .unwrap_or_default(),
                };
                Some(Self {
                    name,
                    allow_new_scales: name != "z"
                        && panel
                            .and_then(|p| p.get("projection"))
                            .and_then(Value::as_str)
                            .unwrap_or("2d")
                            == "2d",
                    label: axis
                        .and_then(|a| a.get("label"))
                        .and_then(Value::as_str)
                        .unwrap_or("")
                        .to_owned(),
                    scale: axis
                        .and_then(|a| a.get("scale"))
                        .and_then(Value::as_str)
                        .unwrap_or("linear")
                        .to_owned(),
                    lo: limit(0),
                    hi: limit(1),
                    date_zone: date.map(|date| date.zone.clone()),
                })
            })
            .collect()
    }
}

#[derive(Deserialize)]
pub(super) struct PanelForm {
    panel: usize,
}

pub(super) async fn select_panel(
    State(state): State<AppState>,
    Form(form): Form<PanelForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    if session.layouts.get(form.panel).is_none() {
        session.error = Some("panel does not exist".into());
    } else {
        session.active_panel = form.panel;
        session.error = None;
        // Order the reply; the figure and its forms stay as they are.
        session.revision += 1;
    }
    fragment(&session, &state.controls)
}

#[derive(Deserialize)]
pub(super) struct AxisForm {
    panel: usize,
    revision: Option<String>,
    axis: String,
    operation: String,
    #[serde(default)]
    text: String,
    #[serde(default)]
    scale: String,
    #[serde(default)]
    lo: String,
    #[serde(default)]
    hi: String,
}

pub(super) async fn set_axis(
    State(state): State<AppState>,
    Form(form): Form<AxisForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    let result = (|| {
        // A date means another instant once the clock of its axis has changed.
        session.check_panel_form(form.revision.as_deref(), form.panel)?;
        if !["x", "y", "y2", "z"].contains(&form.axis.as_str()) {
            return Err("axis must be x, y, y2 or z".into());
        }
        session
            .layouts
            .get(form.panel)
            .ok_or("panel does not exist")?;
        let panel = session
            .spec
            .fields
            .get("panels")
            .and_then(|v| v.get(form.panel));
        if matches!(form.axis.as_str(), "y2" | "z")
            && !panel
                .and_then(|panel| panel.get(&form.axis))
                .is_some_and(Value::is_object)
        {
            return Err("enable the axis before editing it".into());
        }
        let mut fields = Map::from_iter([
            ("panel".into(), Value::from(form.panel)),
            ("axis".into(), Value::from(form.axis.as_str())),
        ]);
        let kind = match form.operation.as_str() {
            "label" => {
                fields.insert("text".into(), Value::from(form.text));
                "SetAxisLabel"
            }
            "scale" => {
                if !["linear", "log", "symlog", "asinh", "logit"].contains(&form.scale.as_str()) {
                    return Err("unknown scale".into());
                }
                fields.insert("scale".into(), Value::from(form.scale));
                "SetScale"
            }
            "limits" => {
                let fields = [
                    ("type", "set_limits".to_owned()),
                    ("axis", form.axis),
                    ("panel", form.panel.to_string()),
                    ("lo", form.lo),
                    ("hi", form.hi),
                ];
                return session.submit(
                    &state.bridge,
                    &fields.map(|(name, text)| (name.to_owned(), text)).into(),
                );
            }
            _ => return Err("unknown axis operation".into()),
        };
        // Granular actions retain temporal clocks, sharing and later axis options.
        session.apply(
            &state.bridge,
            &Action {
                kind: kind.into(),
                fields,
            },
        )
    })();
    if let Err(message) = result {
        session.error = Some(message);
    }
    fragment(&session, &state.controls)
}

#[derive(Deserialize)]
pub(super) struct SecondaryForm {
    panel: usize,
    revision: Option<String>,
    operation: String,
}

pub(super) async fn secondary_axis(
    State(state): State<AppState>,
    Form(form): Form<SecondaryForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    let result = (|| {
        session.check_panel_form(form.revision.as_deref(), form.panel)?;
        session
            .layouts
            .get(form.panel)
            .ok_or("panel does not exist")?;
        let panel = session
            .spec
            .fields
            .get("panels")
            .and_then(|v| v.get(form.panel));
        if panel
            .and_then(|panel| panel.get("projection"))
            .and_then(Value::as_str)
            .unwrap_or("2d")
            != "2d"
        {
            return Err("secondary y requires a 2d panel".into());
        }
        let label = match form.operation.as_str() {
            "enable"
                if !panel
                    .and_then(|panel| panel.get("y2"))
                    .is_some_and(Value::is_object) =>
            {
                Value::from("")
            }
            "remove" => Value::Null,
            _ => return Err("secondary axis is already enabled or operation is invalid".into()),
        };
        session.apply(
            &state.bridge,
            &action(
                "SetSecondaryAxis",
                [("label", label), ("panel", Value::from(form.panel))],
            ),
        )
    })();
    if let Err(message) = result {
        session.error = Some(message);
    }
    fragment(&session, &state.controls)
}

pub(super) async fn setup_z(
    State(state): State<AppState>,
    Form(form): Form<SecondaryForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    let result = (|| {
        session.check_panel_form(form.revision.as_deref(), form.panel)?;
        let panel = session
            .spec
            .fields
            .get("panels")
            .and_then(|v| v.get(form.panel))
            .ok_or("panel does not exist")?;
        if panel.get("projection").and_then(Value::as_str) != Some("3d")
            || panel.get("z").is_some_and(Value::is_object)
            || form.operation != "enable"
        {
            return Err("z setup requires a 3d panel without an existing z axis".into());
        }
        session.apply(
            &state.bridge,
            &action("SetZAxis", [("panel", Value::from(form.panel))]),
        )
    })();
    if let Err(message) = result {
        session.error = Some(message);
    }
    fragment(&session, &state.controls)
}

#[derive(Deserialize)]
pub(super) struct MoveForm {
    panel: usize,
    revision: String,
    kind: String,
    #[serde(default)]
    layer_index: usize,
    x: String,
    y: String,
}

pub(super) async fn move_handle(
    State(state): State<AppState>,
    Form(form): Form<MoveForm>,
) -> Result<Response, WebError> {
    let mut session = lock(&state);
    let result = (|| {
        session
            .check_panel_form(Some(&form.revision), form.panel)
            .map_err(|_| "preview changed; use the current loaded handle")?;
        let layout = session
            .layouts
            .get(form.panel)
            .ok_or("panel does not exist")?;
        let handles = layout
            .get("handles")
            .and_then(Value::as_array)
            .ok_or("no renderer handles")?;
        if !handles.iter().any(|handle| {
            handle.get("kind").and_then(Value::as_str) == Some(&form.kind)
                && (form.kind != "layer-at"
                    || handle.get("layer_index").and_then(Value::as_u64)
                        == Some(form.layer_index as u64))
        }) {
            return Err("handle is unavailable for this projection or artist".into());
        }
        let x = parse_number(&form.x, "x")?;
        let y = parse_number(&form.y, "y")?;
        let point = json!([x, y]);
        let action = match form.kind.as_str() {
            "title" => action(
                "SetTitlePosition",
                [("position", point), ("panel", Value::from(form.panel))],
            ),
            "layer-at" => action(
                "SetLayerAt",
                [
                    ("at", point),
                    ("panel", Value::from(form.panel)),
                    ("layer_index", Value::from(form.layer_index)),
                ],
            ),
            "legend" => {
                let legend = session
                    .spec
                    .fields
                    .get("panels")
                    .and_then(|v| v.get(form.panel))
                    .and_then(|p| p.get("legend"));
                let field = |name| legend.and_then(|legend| legend.get(name)).cloned();
                action(
                    "SetLegend",
                    [
                        ("panel", Value::from(form.panel)),
                        ("bbox_to_anchor", point),
                        ("show", field("show").unwrap_or(Value::Bool(true))),
                        ("title", field("title").unwrap_or(Value::Null)),
                        (
                            "location",
                            field("location").unwrap_or_else(|| "best".into()),
                        ),
                        ("frame", field("frame").unwrap_or(Value::Bool(false))),
                        ("ncols", field("ncols").unwrap_or(Value::Null)),
                        ("handler", field("handler").unwrap_or(Value::Null)),
                    ],
                )
            }
            _ => return Err("unknown handle".into()),
        };
        session.apply(&state.bridge, &action)
    })();
    if let Err(message) = result {
        session.error = Some(message);
    }
    fragment(&session, &state.controls)
}
