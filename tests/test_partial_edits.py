"""Changing one property leaves its neighbours alone."""

import mudplot as mp
import pytest
from mudplot import actions as A


def _plot():
    data = {"x": [1, 2, 3], "y": [1, 4, 9], "g": ["a", "b", "a"]}
    return mp.plot(data).line("x", "y", group="g", line_width=2, label=None)


def test_edit_layer_changes_only_the_named_fields():
    plot = _plot().edit_layer(0, color="red", value_labels=True, label_format=".1f")
    layer = plot.spec.panels[0].layers[0]
    assert (layer.color, layer.line_width, layer.group) == ("red", 2, "g")
    plot.edit_layer(0, color=None)  # an explicit None clears one field
    layer = plot.spec.panels[0].layers[0]
    assert (layer.color, layer.value_labels) == (None, True)
    assert mp.apply(plot.action_log) == plot.spec


def test_edit_layer_decodes_nested_models_like_a_saved_file():
    data = {"c": ["a", "b"], "v": [1, 2]}
    plot = mp.plot(data).bar("c", "v")
    plot.dispatch(A.UpdateLayer(0, {"bar_geometry": {"multiple": "stack"}}))
    assert plot.spec.panels[0].layers[0].bar_geometry.multiple == "stack"
    with pytest.raises(ValueError, match="mulitple"):
        plot.dispatch(A.UpdateLayer(0, {"bar_geometry": {"mulitple": "stack"}}))


@pytest.mark.parametrize(
    "index, change",
    [(3, {"color": "red"}), (-1, {"color": "red"}), (0, {"type": "bar"})],
)
def test_edit_layer_refuses_other_layers_and_another_type(index, change):
    plot = _plot()
    before = plot.to_json()
    with pytest.raises((IndexError, ValueError)):
        plot.dispatch(A.UpdateLayer(index, change))
    assert plot.to_json() == before


def test_edit_legend_keeps_the_other_settings():
    plot = _plot().legend(title="Method", ncols=2, frame=True)
    legend = plot.edit_legend(location="outside top").spec.panels[0].legend
    assert (legend.title, legend.ncols, legend.frame) == ("Method", 2, True)
    assert legend.location == "outside top"


def test_a_new_title_keeps_its_citation():
    plot = _plot().labels(title="A").title_reference(citation="smith2020")
    panel = plot.labels(title="B").spec.panels[0]
    assert (panel.title, panel.title_citation) == ("B", "smith2020")


def test_a_second_call_for_y2_or_z_changes_only_what_it_names():
    plot = _plot().secondary_yaxis("Rate", scale="log", limits=[1, 10])
    axis = plot.secondary_yaxis("Rate (Hz)").spec.panels[0].y2
    assert (axis.label, axis.scale, list(axis.limits)) == ("Rate (Hz)", "log", [1, 10])
    points = {"x": [1, 2], "y": [1, 2], "z": [1, 2]}
    solid = mp.plot(points).scatter3d("x", "y", "z").zlabel("Z", limits=[0, 5])
    axis = solid.zlabel("Height").spec.panels[0].z
    assert (axis.label, list(axis.limits)) == ("Height", [0, 5])


def test_old_full_replacement_actions_replay_unchanged():
    plot = _plot().legend(title="Method", ncols=2)
    plot.dispatch(A.SetLegend(location="upper left"))
    legend = plot.spec.panels[0].legend
    assert (legend.title, legend.ncols) == (None, None)


def test_an_edit_takes_numpy_numbers():
    np = pytest.importorskip("numpy")
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).line("x", "y")
    plot.font(size=np.float64(9)).edit_layer(0, line_width=np.float64(1.5))
    assert plot.spec.panels[0].layers[0].line_width == 1.5
    assert type(plot.spec.theme.font.size) is float


def test_an_edit_cannot_add_a_transform_that_the_layer_ignores():
    plot = mp.plot({"x": [1, 2], "y": [1, 2]}).scatter("x", "y")
    before = plot.to_json()
    with pytest.raises(ValueError, match="transform"):
        plot.edit_layer(0, transforms=[{"role": "x", "name": "log"}])
    assert plot.to_json() == before


def test_an_empty_label_clears_the_label_of_a_configured_axis():
    plot = mp.plot({"x": [0, 1], "y": [0, 1]}).line("x", "y")
    plot.secondary_yaxis("Rate", limits=[1, 10]).secondary_yaxis(scale="log")
    assert plot.spec.panels[0].y2.label == "Rate"
    plot.secondary_yaxis("")
    assert plot.spec.panels[0].y2.label == ""
    assert plot.spec.panels[0].y2.limits == [1, 10]


def test_an_edit_keeps_what_the_transforms_of_a_layer_need():
    plot = mp.plot({"v": [1, 10]})
    plot.hist("v", element="bars", transforms=[{"role": "x", "name": "log"}])
    before = plot.to_json()
    with pytest.raises(ValueError, match="transform"):
        plot.edit_layer(0, histogram=None)
    assert plot.to_json() == before
    plot.edit_layer(0, transforms=None, histogram=None)
    assert mp.validate(plot.spec) == []
