# /// script
# dependencies = []
# 
# [tool.griptape-nodes]
# name = "test_glb_to_usdz"
# schema_version = "0.21.0"
# engine_version_created_with = "0.108.0"
# node_libraries_referenced = [["USD Tools", "0.1.0"], ["Griptape Nodes Library", "0.90.3"]]
# node_types_used = [["Griptape Nodes Library", "DisplayText"], ["Griptape Nodes Library", "EndFlow"], ["Griptape Nodes Library", "LoadThreeD"], ["Griptape Nodes Library", "StartFlow"], ["USD Tools", "GlbToUsd"]]
# is_griptape_provided = false
# is_template = false
# is_internal = false
# creation_date = 2026-11-11T09:22:56.024793Z
# last_modified_date = 2026-11-11T10:01:50.184748Z
# workflow_shape = "{\"inputs\":{\"Start Flow\":{\"exec_out\":{\"name\":\"exec_out\",\"tooltip\":\"Connection to the next node in the execution chain\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":false,\"mode_allowed_output\":true,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Flow Out\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"text\":{\"name\":\"text\",\"tooltip\":\"Enter text/string for text.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null}}},\"outputs\":{\"End Flow\":{\"exec_in\":{\"name\":\"exec_in\",\"tooltip\":\"Control path when the flow completed successfully\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Succeeded\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"failed\":{\"name\":\"failed\",\"tooltip\":\"Control path when the flow failed\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Failed\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"was_successful\":{\"name\":\"was_successful\",\"tooltip\":\"Indicates whether it completed without errors.\",\"type\":\"bool\",\"input_types\":[\"bool\"],\"output_type\":\"bool\",\"default_value\":false,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"result_details\":{\"name\":\"result_details\",\"tooltip\":\"Details about the operation result\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"Details about the completion or failure will be shown here.\"},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"usd_model\":{\"name\":\"usd_model\",\"tooltip\":\"New parameter\",\"type\":\"ThreeDUrlArtifact\",\"input_types\":[\"any\"],\"output_type\":\"ThreeDUrlArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"clickable_file_browser\":true,\"hide_label\":false,\"hide_property\":false,\"display_name\":\"USD\",\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}}}"
# 
# ///

import argparse
import asyncio
import json
import logging
from griptape_nodes.bootstrap.workflow_executors.local_workflow_executor import LocalWorkflowExecutor
from griptape_nodes.bootstrap.workflow_executors.workflow_executor import WorkflowExecutor
from griptape_nodes.node_library.library_registry import IconVariant, NodeDeprecationMetadata, NodeMetadata
from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest, GetTopLevelFlowRequest, GetTopLevelFlowResultSuccess
from griptape_nodes.retained_mode.events.library_events import RegisterLibraryFromFileRequest
from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, AlterParameterDetailsRequest, SetParameterValueRequest
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes.serialization.values import decode_value
from typing import Any

async def build_workflow() -> None:
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='USD Tools', perform_discovery_if_not_found=True))
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='Griptape Nodes Library', perform_discovery_if_not_found=True))
    # Every unique parameter value, stored once and keyed by a hash of its content.
    # Values that aren't plain data carry a '$type' naming their class; decode_value rebuilds them.
    top_level_unique_values_dict = {'0adde035bc92a3092767e651cd3a3da9': {'$type': 'griptape_nodes_library.three_d.three_d_artifact:ThreeDUrlArtifact', 'type': 'ThreeDUrlArtifact', 'id': '4baa348b449741ed8348f89ea1085183', 'reference': None, 'meta': {}, 'name': '4baa348b449741ed8348f89ea1085183', 'value': '{inputs}/3d/tripo_model_v002.glb'}, '74bf4464aaebc2369d0d44c0af5a3f74': 'usdc', '69578b7dd7723fa14e3625d59cc124dc': 'Both', 'b84abcad3832cca0f253c749514a2575': 'converted_model.usdz', '2d89decab213393e190b307774700d98': {'$type': 'griptape_nodes_library.three_d.three_d_artifact:ThreeDUrlArtifact', 'type': 'ThreeDUrlArtifact', 'id': 'f97d2fe523844e679a97fec2dd13dbaf', 'reference': None, 'meta': {'filename': 'converted_model_v001.usdc', 'format': 'usdc'}, 'name': 'f97d2fe523844e679a97fec2dd13dbaf', 'value': '{outputs}/3d/converted_model_v001.usdc'}, 'b5bea41b6c623f7c09f1bf24dcae58eb': True, '26d9beb718f1a99f3e3e1151af5e4747': 'Saved converted_model_v001.usdc (usdc, Both).\n1 mesh(es), 5,352 triangles, 1 material(s).\n3 texture(s) written beside the USD.', '6e0128452c5c2ccd5f83b53b20c69bb8': '{inputs}/3d/tripo_model_v002.glb', '6193601e6752aa3e9a42665e6252e391': '[SUCCEEDED] No connection provided for success or failure, assuming successful', '12ae32cb1ec02d01eda3581b127c1fee': '', '02f3e9a4b01dca4d8cd502d676caed13': '{outputs}/3d/converted_model_v001.usdz'}
    # Create the Flow, then do work within it as context.
    flow0_name = (await GriptapeNodes.ahandle_request(CreateFlowRequest(parent_flow_name=None, flow_name='ControlFlow_1', set_as_new_context=False, metadata={}))).flow_name
    with GriptapeNodes.ContextManager().flow(flow0_name):
        node0_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='GlbToUsd', specific_library_name='USD Tools', node_name='GLB to USD', metadata={'position': {'x': 988.2599220055948, 'y': 391.1436697378516}, 'tempId': 'placing-1794390338827-zqn9gq', 'library_node_metadata': {'category': 'USD', 'description': 'Convert a GLB/glTF model (e.g. Tripo output) to usdz, usdc or usda with UsdPreviewSurface, MaterialX or both.', 'display_name': 'GLB to USD', 'tags': ['3d', 'usd', 'gltf', 'glb', 'materialx', 'convert'], 'icon': None, 'color': None, 'group': None, 'deprecation': None, 'is_node_group': None, 'declarations': [], 'resolved_model_usage': []}, 'library': 'USD Tools', 'node_type': 'GlbToUsd', 'showaddparameter': False, 'size': {'width': 600, 'height': 824}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='output_file', traits=[{'trait_name': 'FileSystemPicker', 'trait_module': 'griptape_nodes.traits.file_system_picker', 'trait_state': {}}, {'trait_name': 'Button', 'trait_module': 'griptape_nodes.traits.button', 'trait_state': {}}], initial_setup=True))
        node1_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='LoadThreeD', specific_library_name='Griptape Nodes Library', node_name='tripo_model_v003', metadata={'position': {'x': 233.8721450304996, 'y': 443.19348136149335}, 'tempId': 'filedrop-1794390440725-ejolz', 'library_node_metadata': {'category': '3D', 'description': 'Loads a 3D file into your workflow', 'display_name': 'Load 3D', 'tags': ['3d', 'file', 'load'], 'icon': None, 'color': None, 'group': 'Input/Output', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'LoadThreeD', 'showaddparameter': False, 'size': {'width': 600, 'height': 588}}, resolution='resolved', initial_setup=True))).node_name
        node2_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='EndFlow', specific_library_name='Griptape Nodes Library', node_name='End Flow', metadata={'position': {'x': 2045.5084435117317, 'y': 347.2998709791999}, 'tempId': 'placing-1794390451872-jutkxn', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the end of a workflow and return parameters from the flow', 'display_name': 'End Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'EndFlow', 'showaddparameter': True, 'size': {'width': 600, 'height': 300}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='usd_model', default_value='', tooltip='New parameter', type='ThreeDUrlArtifact', input_types=['any'], output_type='ThreeDUrlArtifact', ui_options={'clickable_file_browser': True, 'hide_label': False, 'hide_property': False, 'display_name': 'USD', 'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
        node3_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='StartFlow', specific_library_name='Griptape Nodes Library', node_name='Start Flow', metadata={'position': {'x': -457.32457577239205, 'y': 443.19348136149335}, 'tempId': 'placing-1794390468759-y692ma', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the start of a workflow and pass parameters into the flow', 'display_name': 'Start Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'StartFlow', 'showaddparameter': True, 'size': {'width': 600, 'height': 190}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='text', default_value='THIS IS A VALUE', tooltip='Enter text/string for text.', type='str', input_types=['str'], output_type='str', ui_options={'is_custom': True, 'is_user_added': True, 'multiline': False, 'markdown': False, 'step': 1}, traits=[], initial_setup=True))
        node4_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DisplayText', specific_library_name='Griptape Nodes Library', node_name='Display Text', metadata={'position': {'x': 2009.166262851568, 'y': 1013.764207547111}, 'tempId': 'placing-1794390636267-oaz1p', 'library_node_metadata': {'category': 'text', 'description': 'DisplayText node', 'display_name': 'Display Text', 'tags': ['text', 'display'], 'icon': None, 'color': None, 'group': 'display', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'DisplayText', 'showaddparameter': False, 'size': {'width': 600, 'height': 236}}, initial_setup=True))).node_name
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='3d', target_node_name=node0_name, target_parameter_name='model', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='usd_model', target_node_name=node2_name, target_parameter_name='usd_model', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='exec_out', target_node_name=node2_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='failure', target_node_name=node2_name, target_parameter_name='failed', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='exec_out', target_node_name=node1_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='usd_model', target_node_name=node4_name, target_parameter_name='text', initial_setup=True))
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='model', node_name=node0_name, value=decode_value(top_level_unique_values_dict['0adde035bc92a3092767e651cd3a3da9']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='output_format', node_name=node0_name, value=decode_value(top_level_unique_values_dict['74bf4464aaebc2369d0d44c0af5a3f74']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='material_mode', node_name=node0_name, value=decode_value(top_level_unique_values_dict['69578b7dd7723fa14e3625d59cc124dc']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='output_file', node_name=node0_name, value=decode_value(top_level_unique_values_dict['b84abcad3832cca0f253c749514a2575']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='usd_model', node_name=node0_name, value=decode_value(top_level_unique_values_dict['2d89decab213393e190b307774700d98']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node0_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node0_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node0_name, value=decode_value(top_level_unique_values_dict['26d9beb718f1a99f3e3e1151af5e4747']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node0_name, value=decode_value(top_level_unique_values_dict['26d9beb718f1a99f3e3e1151af5e4747']), initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node1_name, value=decode_value(top_level_unique_values_dict['0adde035bc92a3092767e651cd3a3da9']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='3d', node_name=node1_name, value=decode_value(top_level_unique_values_dict['0adde035bc92a3092767e651cd3a3da9']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='path', node_name=node1_name, value=decode_value(top_level_unique_values_dict['6e0128452c5c2ccd5f83b53b20c69bb8']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node2_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node2_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node2_name, value=decode_value(top_level_unique_values_dict['6193601e6752aa3e9a42665e6252e391']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node2_name, value=decode_value(top_level_unique_values_dict['6193601e6752aa3e9a42665e6252e391']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='usd_model', node_name=node2_name, value=decode_value(top_level_unique_values_dict['2d89decab213393e190b307774700d98']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='usd_model', node_name=node2_name, value=decode_value(top_level_unique_values_dict['2d89decab213393e190b307774700d98']), initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node3_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node4_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node4_name, value=decode_value(top_level_unique_values_dict['02f3e9a4b01dca4d8cd502d676caed13']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node4_name, value=decode_value(top_level_unique_values_dict['02f3e9a4b01dca4d8cd502d676caed13']), initial_setup=True, is_output=True))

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
        workflow_executor = LocalWorkflowExecutor(skip_library_loading=True, workflows_to_register=[__file__], **kwargs)
    async with workflow_executor as executor:
        GriptapeNodes.ContextManager().push_workflow(file_path=__file__)
        await build_workflow()
        await _ensure_workflow_context()
        await executor.arun(flow_input=input, **kwargs)
    return executor.output

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    LocalWorkflowExecutor.add_cli_arguments(parser)
    parser.add_argument('--json-input', default=None, help='JSON string containing parameter values. Takes precedence over individual parameter arguments if provided.')
    parser.add_argument('--exec_out', dest='exec_out', default=None, help='Connection to the next node in the execution chain')
    parser.add_argument('--text', dest='text', default=None, help='Enter text/string for text.')
    args = parser.parse_args()
    flow_input = {}
    if args.json_input is not None:
        flow_input = json.loads(args.json_input)
    if args.json_input is None:
        if 'Start Flow' not in flow_input:
            flow_input['Start Flow'] = {}
        if args.exec_out is not None:
            flow_input['Start Flow']['exec_out'] = args.exec_out
        if args.text is not None:
            flow_input['Start Flow']['text'] = args.text
    executor = LocalWorkflowExecutor.from_cli_args(args, skip_library_loading=True, workflows_to_register=[__file__])
    workflow_output = execute_workflow(input=flow_input, workflow_executor=executor)
    print(workflow_output)
