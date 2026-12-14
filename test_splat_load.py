# /// script
# dependencies = []
# 
# [tool.griptape-nodes]
# name = "test_splat_load"
# schema_version = "0.20.0"
# engine_version_created_with = "0.104.0"
# node_libraries_referenced = [["Griptape Nodes Library", "0.88.0"]]
# node_types_used = [["Griptape Nodes Library", "DisplayText"], ["Griptape Nodes Library", "EndFlow"], ["Griptape Nodes Library", "LoadSplat"], ["Griptape Nodes Library", "LoadThreeD"], ["Griptape Nodes Library", "StartFlow"]]
# is_griptape_provided = false
# is_template = false
# is_internal = false
# creation_date = 2026-10-06T12:40:17.060004Z
# last_modified_date = 2026-10-06T13:21:00.431095Z
# workflow_shape = "{\"inputs\":{\"Start Flow\":{\"exec_out\":{\"name\":\"exec_out\",\"tooltip\":\"Connection to the next node in the execution chain\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":false,\"mode_allowed_output\":true,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Flow Out\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"str\":{\"name\":\"str\",\"tooltip\":\"New parameter\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"/Users/kieranwest/Downloads/Summer Camp House/scene.ply\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}},\"outputs\":{\"End Flow\":{\"exec_in\":{\"name\":\"exec_in\",\"tooltip\":\"Control path when the flow completed successfully\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Succeeded\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"failed\":{\"name\":\"failed\",\"tooltip\":\"Control path when the flow failed\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Failed\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"was_successful\":{\"name\":\"was_successful\",\"tooltip\":\"Indicates whether it completed without errors.\",\"type\":\"bool\",\"input_types\":[\"bool\"],\"output_type\":\"bool\",\"default_value\":false,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"result_details\":{\"name\":\"result_details\",\"tooltip\":\"Details about the operation result\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"Details about the completion or failure will be shown here.\"},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"splat_out\":{\"name\":\"splat_out\",\"tooltip\":\"New parameter\",\"type\":\"SplatUrlArtifact\",\"input_types\":[\"any\"],\"output_type\":\"SplatUrlArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"display_name\":\"Splat Out\",\"hide_label\":false,\"hide_property\":false,\"hide\":false,\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"3d\":{\"name\":\"3d\",\"tooltip\":\"New parameter\",\"type\":\"ThreeDUrlArtifact\",\"input_types\":[\"any\"],\"output_type\":\"ThreeDUrlArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"clickable_file_browser\":true,\"expander\":true,\"display_name\":\"3D File or path to 3D file\",\"show_snapshot_button\":true,\"hide_label\":false,\"hide_property\":false,\"hide\":false,\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}}}"
# 
# ///

import argparse
import asyncio
import json
import logging
import pickle
from griptape_nodes.bootstrap.workflow_executors.local_workflow_executor import LocalWorkflowExecutor
from griptape_nodes.bootstrap.workflow_executors.workflow_executor import WorkflowExecutor
from griptape_nodes.node_library.library_registry import IconVariant, NodeDeprecationMetadata, NodeMetadata
from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest, GetTopLevelFlowRequest, GetTopLevelFlowResultSuccess
from griptape_nodes.retained_mode.events.library_events import RegisterLibraryFromFileRequest
from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, AlterParameterDetailsRequest, SetParameterValueRequest
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes_library.splat.splat_artifact import SplatUrlArtifact
from griptape_nodes_library.three_d.three_d_artifact import ThreeDUrlArtifact
from typing import Any

async def build_workflow() -> None:
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='Griptape Nodes Library', perform_discovery_if_not_found=True))
    context_manager = GriptapeNodes.ContextManager()
    if not context_manager.has_current_workflow():
        context_manager.push_workflow(file_path=__file__)
    # 1. We've collated all of the unique parameter values into a dictionary so that we do not have to duplicate them.
    #    This minimizes the size of the code, especially for large objects like serialized image files.
    # 2. We're using a prefix so that it's clear which Flow these values are associated with.
    # 3. The values are serialized using pickle, which is a binary format. This makes them harder to read, but makes
    #    them consistently save and load. It allows us to serialize complex objects like custom classes, which otherwise
    #    would be difficult to serialize.
    top_level_unique_values_dict = {'c061161d-5e5c-4407-97b8-c62733058efa': pickle.loads(b'\x80\x04\x95(\x01\x00\x00\x00\x00\x00\x00\x8c/griptape_nodes_library.three_d.three_d_artifact\x94\x8c\x11ThreeDUrlArtifact\x94\x93\x94)\x81\x94}\x94(\x8c\x04type\x94h\x01\x8c\x0bmodule_name\x94h\x00\x8c\x02id\x94\x8c 70c7695095bd4c27a1b79bbbb8b5cc01\x94\x8c\treference\x94N\x8c\x04meta\x94}\x94\x8c\x04name\x94h\x08\x8c\x16encoding_error_handler\x94\x8c\x06strict\x94\x8c\x08encoding\x94\x8c\x05utf-8\x94\x8c\x05value\x94\x8c7/Users/kieranwest/Downloads/Summer Camp House/scene.ply\x94ub.'), '3f8983d9-7add-476d-90e4-1e2588780144': pickle.loads(b'\x80\x04\x95\x88\x00\x00\x00\x00\x00\x00\x00\x8c\x84{"splats": {"100k": null, "500k": null, "full_res": {"url": "/Users/kieranwest/Downloads/Summer Camp House/scene.ply", "meta": {}}}}\x94.'), 'cc591390-e043-449f-9a87-bb4a41640590': pickle.loads(b'\x80\x04\x95#\x01\x00\x00\x00\x00\x00\x00\x8c+griptape_nodes_library.splat.splat_artifact\x94\x8c\x10SplatUrlArtifact\x94\x93\x94)\x81\x94}\x94(\x8c\x04type\x94h\x01\x8c\x0bmodule_name\x94h\x00\x8c\x02id\x94\x8c b617ef31ab01467bab3ab92fd8f099a0\x94\x8c\treference\x94N\x8c\x04meta\x94}\x94\x8c\x04name\x94h\x08\x8c\x16encoding_error_handler\x94\x8c\x06strict\x94\x8c\x08encoding\x94\x8c\x05utf-8\x94\x8c\x05value\x94\x8c7/Users/kieranwest/Downloads/Summer Camp House/scene.ply\x94ub.'), '58311702-474f-4f16-bac0-3197c3c442c6': pickle.loads(b'\x80\x04\x95;\x00\x00\x00\x00\x00\x00\x00\x8c7/Users/kieranwest/Downloads/Summer Camp House/scene.ply\x94.'), 'eb2bf49b-fe31-475d-af9f-039e7e52cfd4': pickle.loads(b'\x80\x04\x95\x1b\x00\x00\x00\x00\x00\x00\x00\x8c\x17Control Input Selection\x94.'), 'c2086349-b551-4ef8-a554-c31abc13eb58': pickle.loads(b'\x80\x04\x88.'), 'c78733c9-f4ba-416c-b5b7-739431da7e46': pickle.loads(b'\x80\x04\x95[\x00\x00\x00\x00\x00\x00\x00\x8cW[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\nNo details supplied by flow\x94.')}
    # Create the Flow, then do work within it as context.
    flow0_name = (await GriptapeNodes.ahandle_request(CreateFlowRequest(parent_flow_name=None, flow_name='ControlFlow_1', set_as_new_context=False, metadata={}))).flow_name
    with GriptapeNodes.ContextManager().flow(flow0_name):
        node0_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='LoadSplat', specific_library_name='Griptape Nodes Library', node_name='Load Splat', metadata={'position': {'x': 997.1604081166228, 'y': -409.6108305445222}, 'tempId': 'placing-1791290435743-02rrye', 'library_node_metadata': {'category': 'Splat', 'description': 'Load a Gaussian splat from a URL or local file with an inline 3D viewer', 'display_name': 'Load Splat', 'tags': ['splat', '3d', 'load', 'file'], 'icon': 'box', 'color': None, 'group': 'Input/Output', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'LoadSplat', 'showaddparameter': False, 'size': {'width': 600, 'height': 1020}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='viewer_state', ui_options={'display_name': 'Viewer', 'is_full_width': True, 'height': 640, 'multiline': True, 'hide': True}, initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='splat_out', ui_options={'display_name': 'Splat Out', 'hide_label': False, 'hide_property': False, 'hide': False}, initial_setup=True))
        node1_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='StartFlow', specific_library_name='Griptape Nodes Library', node_name='Start Flow', metadata={'position': {'x': -179.91613731676188, 'y': 970.619292093743}, 'tempId': 'placing-1791290552673-7oc6wo', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the start of a workflow and pass parameters into the flow', 'display_name': 'Start Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'StartFlow', 'showaddparameter': True, 'size': {'width': 600, 'height': 233}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='str', default_value='', tooltip='New parameter', type='str', input_types=['str'], output_type='str', ui_options={'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
        node2_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DisplayText', specific_library_name='Griptape Nodes Library', node_name='Display Text', metadata={'position': {'x': 1986.714740039614, 'y': 1255.9526091591808}, 'tempId': 'placing-1791290699134-iafzgt', 'library_node_metadata': {'category': 'text', 'description': 'DisplayText node', 'display_name': 'Display Text', 'tags': ['text', 'display'], 'icon': None, 'color': None, 'group': 'display', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'DisplayText', 'showaddparameter': False, 'size': {'width': 600, 'height': 236}}, resolution='resolved', initial_setup=True))).node_name
        node3_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='LoadThreeD', specific_library_name='Griptape Nodes Library', node_name='Load 3D', metadata={'position': {'x': 1018.8613302425292, 'y': 695.8438370483352}, 'tempId': 'placing-1791291150046-qk35cv', 'library_node_metadata': {'category': '3D', 'description': 'Loads a 3D file into your workflow', 'display_name': 'Load 3D', 'tags': ['3d', 'file', 'load'], 'icon': None, 'color': None, 'group': 'Input/Output', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'LoadThreeD', 'showaddparameter': False, 'size': {'width': 600, 'height': 380}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='3d', settable=False, ui_options={'clickable_file_browser': True, 'expander': True, 'display_name': '3D File or path to 3D file', 'show_snapshot_button': True, 'hide_label': False, 'hide_property': False, 'hide': False}, initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='path', settable=False, initial_setup=True))
        node4_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='EndFlow', specific_library_name='Griptape Nodes Library', node_name='End Flow', metadata={'library_node_metadata': {'category': 'workflows', 'description': 'Define the end of a workflow and return parameters from the flow', 'display_name': 'End Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'EndFlow', 'showaddparameter': True, 'position': {'x': 2327.9202330745293, 'y': 1351.1742787562089}, 'size': {'width': 620, 'height': 620}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node4_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='splat_out', default_value='', tooltip='New parameter', type='SplatUrlArtifact', input_types=['any'], output_type='SplatUrlArtifact', ui_options={'display_name': 'Splat Out', 'hide_label': False, 'hide_property': False, 'hide': False, 'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='3d', default_value='', tooltip='New parameter', type='ThreeDUrlArtifact', input_types=['any'], output_type='ThreeDUrlArtifact', ui_options={'clickable_file_browser': True, 'expander': True, 'display_name': '3D File or path to 3D file', 'show_snapshot_button': True, 'hide_label': False, 'hide_property': False, 'hide': False, 'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='splat_out', target_node_name=node2_name, target_parameter_name='text', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='str', target_node_name=node3_name, target_parameter_name='3d', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='splat_out', target_node_name=node4_name, target_parameter_name='splat_out', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='3d', target_node_name=node4_name, target_parameter_name='3d', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='exec_out', target_node_name=node4_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='3d', target_node_name=node0_name, target_parameter_name='splat_full_res', initial_setup=True))
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='splat_full_res', node_name=node0_name, value=top_level_unique_values_dict['c061161d-5e5c-4407-97b8-c62733058efa'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='viewer_state', node_name=node0_name, value=top_level_unique_values_dict['3f8983d9-7add-476d-90e4-1e2588780144'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='viewer_state', node_name=node0_name, value=top_level_unique_values_dict['3f8983d9-7add-476d-90e4-1e2588780144'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='splat_out', node_name=node0_name, value=top_level_unique_values_dict['cc591390-e043-449f-9a87-bb4a41640590'], initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='str', node_name=node1_name, value=top_level_unique_values_dict['58311702-474f-4f16-bac0-3197c3c442c6'], initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node2_name, value=top_level_unique_values_dict['58311702-474f-4f16-bac0-3197c3c442c6'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node2_name, value=top_level_unique_values_dict['58311702-474f-4f16-bac0-3197c3c442c6'], initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node3_name, value=top_level_unique_values_dict['c061161d-5e5c-4407-97b8-c62733058efa'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node3_name, value=top_level_unique_values_dict['c061161d-5e5c-4407-97b8-c62733058efa'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='path', node_name=node3_name, value=top_level_unique_values_dict['58311702-474f-4f16-bac0-3197c3c442c6'], initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node4_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='exec_in', node_name=node4_name, value=top_level_unique_values_dict['eb2bf49b-fe31-475d-af9f-039e7e52cfd4'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node4_name, value=top_level_unique_values_dict['c2086349-b551-4ef8-a554-c31abc13eb58'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node4_name, value=top_level_unique_values_dict['c2086349-b551-4ef8-a554-c31abc13eb58'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node4_name, value=top_level_unique_values_dict['c78733c9-f4ba-416c-b5b7-739431da7e46'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node4_name, value=top_level_unique_values_dict['c78733c9-f4ba-416c-b5b7-739431da7e46'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='splat_out', node_name=node4_name, value=top_level_unique_values_dict['cc591390-e043-449f-9a87-bb4a41640590'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='splat_out', node_name=node4_name, value=top_level_unique_values_dict['cc591390-e043-449f-9a87-bb4a41640590'], initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node4_name, value=top_level_unique_values_dict['c061161d-5e5c-4407-97b8-c62733058efa'], initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node4_name, value=top_level_unique_values_dict['c061161d-5e5c-4407-97b8-c62733058efa'], initial_setup=True, is_output=True))

async def _ensure_workflow_context():
    context_manager = GriptapeNodes.ContextManager()
    if not context_manager.has_current_flow():
        top_level_flow_request = GetTopLevelFlowRequest()
        top_level_flow_result = await GriptapeNodes.ahandle_request(top_level_flow_request)
        if isinstance(top_level_flow_result, GetTopLevelFlowResultSuccess) and top_level_flow_result.flow_name is not None:
            flow_manager = GriptapeNodes.FlowManager()
            flow_obj = flow_manager.get_flow_by_name(top_level_flow_result.flow_name)
            context_manager.push_flow(flow_obj)

def execute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    return asyncio.run(aexecute_workflow(input=input, workflow_executor=workflow_executor, **kwargs))

async def aexecute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    if workflow_executor is None:
        kwargs.setdefault('pickle_control_flow_result', False)
        workflow_executor = LocalWorkflowExecutor(skip_library_loading=True, workflows_to_register=[__file__], **kwargs)
    async with workflow_executor as executor:
        await build_workflow()
        await _ensure_workflow_context()
        await executor.arun(flow_input=input, **kwargs)
    return executor.output

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    LocalWorkflowExecutor.add_cli_arguments(parser, pickle_control_flow_result_default=False)
    parser.add_argument('--json-input', default=None, help='JSON string containing parameter values. Takes precedence over individual parameter arguments if provided.')
    parser.add_argument('--exec_out', dest='exec_out', default=None, help='Connection to the next node in the execution chain')
    parser.add_argument('--str', dest='str', default=None, help='New parameter')
    args = parser.parse_args()
    flow_input = {}
    if args.json_input is not None:
        flow_input = json.loads(args.json_input)
    if args.json_input is None:
        if 'Start Flow' not in flow_input:
            flow_input['Start Flow'] = {}
        if args.exec_out is not None:
            flow_input['Start Flow']['exec_out'] = args.exec_out
        if args.str is not None:
            flow_input['Start Flow']['str'] = args.str
    executor = LocalWorkflowExecutor.from_cli_args(args, skip_library_loading=True, workflows_to_register=[__file__])
    workflow_output = execute_workflow(input=flow_input, workflow_executor=executor)
    print(workflow_output)
