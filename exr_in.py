# /// script
# dependencies = []
# 
# [tool.griptape-nodes]
# name = "test_EXR_IO"
# schema_version = "0.21.0"
# engine_version_created_with = "0.108.0"
# node_libraries_referenced = [["Griptape Nodes Library", "0.90.3"], ["OpenEXR Library", "0.4.0"], ["OpenColorIO Library", "1.0.0"]]
# node_types_used = [["Griptape Nodes Library", "DisplayText"], ["Griptape Nodes Library", "EndFlow"], ["Griptape Nodes Library", "StartFlow"], ["OpenEXR Library", "LoadEXR"]]
# description = "tests exr input/output"
# is_griptape_provided = false
# is_template = true
# is_internal = false
# creation_date = 2026-11-13T12:51:02.302089Z
# last_modified_date = 2026-11-16T13:23:24.193319Z
# workflow_shape = "{\"inputs\":{\"Start Flow\":{\"exec_out\":{\"name\":\"exec_out\",\"tooltip\":\"Connection to the next node in the execution chain\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":false,\"mode_allowed_output\":true,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Flow Out\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"path\":{\"name\":\"path\",\"tooltip\":\"New parameter\",\"type\":\"ImageArtifact\",\"input_types\":[\"ImageArtifact\",\"ImageUrlArtifact\"],\"output_type\":\"ImageArtifact\",\"default_value\":\"/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"fileSystemPicker\":{\"allowFiles\":true,\"allowDirectories\":false,\"allowSequences\":true,\"multiple\":false,\"workspaceOnly\":false,\"allowCreate\":false,\"allowRename\":false,\"fileExtensions\":[\".exr\"]},\"is_custom\":true,\"is_user_added\":true,\"hide\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}},\"outputs\":{\"End Flow\":{\"exec_in\":{\"name\":\"exec_in\",\"tooltip\":\"Control path when the flow completed successfully\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Succeeded\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"failed\":{\"name\":\"failed\",\"tooltip\":\"Control path when the flow failed\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Failed\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"was_successful\":{\"name\":\"was_successful\",\"tooltip\":\"Indicates whether it completed without errors.\",\"type\":\"bool\",\"input_types\":[\"bool\"],\"output_type\":\"bool\",\"default_value\":false,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"result_details\":{\"name\":\"result_details\",\"tooltip\":\"Details about the operation result\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"Details about the completion or failure will be shown here.\"},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"parts\":{\"name\":\"parts\",\"tooltip\":\"New parameter\",\"type\":\"list[EXRPartArtifact]\",\"input_types\":[\"list[EXRPartArtifact]\"],\"output_type\":\"list[EXRPartArtifact]\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"display_name\":\"Parts\",\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"text\":{\"name\":\"text\",\"tooltip\":\"New parameter\",\"type\":\"str\",\"input_types\":[\"any\"],\"output_type\":\"str\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"The text content to display\",\"hide_label\":false,\"hide_property\":false,\"is_custom\":true,\"is_user_added\":true},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}}}"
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
from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, AlterParameterDetailsRequest, AlterParameterGroupDetailsRequest, SetParameterValueRequest
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes.serialization.values import decode_value
from typing import Any

async def build_workflow() -> None:
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='Griptape Nodes Library', perform_discovery_if_not_found=True))
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='OpenEXR Library', perform_discovery_if_not_found=True))
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='OpenColorIO Library', perform_discovery_if_not_found=True))
    # Every unique parameter value, stored once and keyed by a hash of its content.
    # Values that aren't plain data carry a '$type' naming their class; decode_value rebuilds them.
    top_level_unique_values_dict = {'121e1fb4b42f8e1352ecedf718da96eb': '/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr', '13d5bb126f2602fdfac6dceeb7c847be': 'Control Input Selection', 'b5bea41b6c623f7c09f1bf24dcae58eb': True, '6b06155a59a5eeebbb00a41e11822027': '[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED]\n[SUCCEEDED] No connection provided for success or failure, assuming successful', '12ae32cb1ec02d01eda3581b127c1fee': '', '5feceb66ffc86f38d952786c6d696c79': 0, 'bfa0ec8bdf2946547879d50a68687ea3': 2048, '46b724b2f85d4f7bd485423a04bcf2cf': 1556, '6b86b273ff34fce19d6b804eff5a3f57': 1, '4e07408562bedb8b60ce05c1decfe3ad': 3, '807a829ccfd554bfa3cf894d87867d49': 'ZIPS_COMPRESSION', '091107e90ce8dd540a200a9f3008899b': 'scanlineimage', 'd0ff5974b6aa52cf562bea5921840c03': 1.0, '2bcec31b332bfa463a18dc2359198044': '0,0 - 2047,1555', 'c89a148be40e6752261e3038609a4b68': '{}', 'ed57209caebbe4fb2578abccc45f90d4': '{\n  "nuke/full_layer_names": 0,\n  "nuke/node_hash": "249d5d66a77c9a94",\n  "nuke/version": "18.0v1.630363d",\n  "version": 1\n}', '2944ef3782940e5281bec8e45f2467a0': {'$type': 'griptape_nodes_openexr.exr.exr_header_artifact:EXRChannelArtifact', 'file_path': '/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr', 'part_index': 0, 'channel': {'$type': 'griptape_nodes_openexr.exr.exr_types:EXRChannelInfo', 'name': 'R', 'pixel_type': {'$type': 'griptape_nodes_openexr.exr.exr_types:PixelType', '$value': 'half'}, 'x_sampling': 1, 'y_sampling': 1}}, '23dbbe1dea7ab07d47b188f253871b9e': {'$type': 'griptape_nodes_openexr.exr.exr_header_artifact:EXRChannelArtifact', 'file_path': '/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr', 'part_index': 0, 'channel': {'$type': 'griptape_nodes_openexr.exr.exr_types:EXRChannelInfo', 'name': 'G', 'pixel_type': {'$type': 'griptape_nodes_openexr.exr.exr_types:PixelType', '$value': 'half'}, 'x_sampling': 1, 'y_sampling': 1}}, '7b9483876b05e12b5452b017e3766f5a': {'$type': 'griptape_nodes_openexr.exr.exr_header_artifact:EXRChannelArtifact', 'file_path': '/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr', 'part_index': 0, 'channel': {'$type': 'griptape_nodes_openexr.exr.exr_types:EXRChannelInfo', 'name': 'B', 'pixel_type': {'$type': 'griptape_nodes_openexr.exr.exr_types:PixelType', '$value': 'half'}, 'x_sampling': 1, 'y_sampling': 1}}, '474544569e68d8e78bbd824fbdd1ab03': 'Loaded 2048×1556, 1 part(s), 3 channel(s)'}
    # Create the Flow, then do work within it as context.
    flow0_name = (await GriptapeNodes.ahandle_request(CreateFlowRequest(parent_flow_name=None, flow_name='ControlFlow_1', set_as_new_context=False, metadata={}))).flow_name
    with GriptapeNodes.ContextManager().flow(flow0_name):
        node0_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='StartFlow', specific_library_name='Griptape Nodes Library', node_name='Start Flow', metadata={'position': {'x': 372.1041851813367, 'y': -85.84248754019228}, 'tempId': 'placing-1794574278455-kot3vk', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the start of a workflow and pass parameters into the flow', 'display_name': 'Start Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'StartFlow', 'showaddparameter': True, 'size': {'width': 600, 'height': 345}}, resolution='resolved', initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='path', default_value='', tooltip='New parameter', type='ImageArtifact', input_types=['ImageArtifact', 'ImageUrlArtifact'], output_type='ImageArtifact', ui_options={'fileSystemPicker': {'allowFiles': True, 'allowDirectories': False, 'allowSequences': True, 'multiple': False, 'workspaceOnly': False, 'allowCreate': False, 'allowRename': False, 'fileExtensions': ['.exr']}, 'is_custom': True, 'is_user_added': True, 'hide': False, 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
        node1_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='EndFlow', specific_library_name='Griptape Nodes Library', node_name='End Flow', metadata={'position': {'x': 3014.178495492577, 'y': -268.6073655473982}, 'tempId': 'placing-1794575703925-4pnj5j', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the end of a workflow and return parameters from the flow', 'display_name': 'End Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'EndFlow', 'showaddparameter': True, 'size': {'width': 600, 'height': 588}}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='parts', default_value='', tooltip='New parameter', type='list[EXRPartArtifact]', input_types=['list[EXRPartArtifact]'], output_type='list[EXRPartArtifact]', ui_options={'display_name': 'Parts', 'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='text', default_value='', tooltip='New parameter', type='str', input_types=['any'], output_type='str', ui_options={'multiline': True, 'placeholder_text': 'The text content to display', 'hide_label': False, 'hide_property': False, 'is_custom': True, 'is_user_added': True}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterGroupDetailsRequest(group_name='Status', ui_options={'collapsed': False}, initial_setup=True))
        node2_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='LoadEXR', specific_library_name='OpenEXR Library', node_name='Load EXR', metadata={'position': {'x': 1651.5643780466798, 'y': -57.28607886281816}, 'tempId': 'placing-1794578129425-cwpznd', 'library_node_metadata': {'category': 'exr', 'description': 'Load an OpenEXR file and expose its metadata (parts, channels, attributes) without reading pixels', 'display_name': 'Load EXR', 'tags': None, 'icon': 'file-search', 'color': None, 'group': 'load', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'OpenEXR Library', 'node_type': 'LoadEXR', 'showaddparameter': False, 'size': {'width': 600, 'height': 744}, '_file_path': '/Users/kieranwest/Documents/GriptapeNodes/Nuke Testing Project/inputs/images/Griptape1__path.exr', '_file_hash': '6c1ed17c8ce72283bc82ec5e447e166a849657a33bd4b0773cf3f2a0d25c3b17'}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='channel_R', tooltip="Channel 'R', type=half, x_sampling=1, y_sampling=1", allow_variable_substitution=True, initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='channel_G', tooltip="Channel 'G', type=half, x_sampling=1, y_sampling=1", allow_variable_substitution=True, initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterDetailsRequest(parameter_name='channel_B', tooltip="Channel 'B', type=half, x_sampling=1, y_sampling=1", allow_variable_substitution=True, initial_setup=True))
            await GriptapeNodes.ahandle_request(AlterParameterGroupDetailsRequest(group_name='EXR Info', ui_options={'collapsed': False}, initial_setup=True))
        node3_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DisplayText', specific_library_name='Griptape Nodes Library', node_name='Display Text', metadata={'position': {'x': 1807.5525995255384, 'y': -525.5617131765582}, 'tempId': 'placing-1794578290836-2u8il3', 'library_node_metadata': {'category': 'text', 'description': 'DisplayText node', 'display_name': 'Display Text', 'tags': ['text', 'display'], 'icon': None, 'color': None, 'group': 'display', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'DisplayText', 'showaddparameter': False, 'size': {'width': 600, 'height': 236}}, resolution='resolved', initial_setup=True))).node_name
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='path', target_node_name=node2_name, target_parameter_name='file_path', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='parts', target_node_name=node1_name, target_parameter_name='parts', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='exec_out', target_node_name=node3_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='path', target_node_name=node3_name, target_parameter_name='text', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='text', target_node_name=node1_name, target_parameter_name='text', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='exec_out', target_node_name=node1_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='failure', target_node_name=node1_name, target_parameter_name='failed', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='exec_out', target_node_name=node2_name, target_parameter_name='exec_in', initial_setup=True))
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='path', node_name=node0_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='exec_in', node_name=node1_name, value=decode_value(top_level_unique_values_dict['13d5bb126f2602fdfac6dceeb7c847be']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node1_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node1_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node1_name, value=decode_value(top_level_unique_values_dict['6b06155a59a5eeebbb00a41e11822027']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node1_name, value=decode_value(top_level_unique_values_dict['6b06155a59a5eeebbb00a41e11822027']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='parts', node_name=node1_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node1_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node1_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_path', node_name=node2_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='image_width', node_name=node2_name, value=decode_value(top_level_unique_values_dict['5feceb66ffc86f38d952786c6d696c79']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='image_width', node_name=node2_name, value=decode_value(top_level_unique_values_dict['bfa0ec8bdf2946547879d50a68687ea3']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='image_height', node_name=node2_name, value=decode_value(top_level_unique_values_dict['5feceb66ffc86f38d952786c6d696c79']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='image_height', node_name=node2_name, value=decode_value(top_level_unique_values_dict['46b724b2f85d4f7bd485423a04bcf2cf']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='part_count', node_name=node2_name, value=decode_value(top_level_unique_values_dict['5feceb66ffc86f38d952786c6d696c79']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='part_count', node_name=node2_name, value=decode_value(top_level_unique_values_dict['6b86b273ff34fce19d6b804eff5a3f57']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='channel_count', node_name=node2_name, value=decode_value(top_level_unique_values_dict['5feceb66ffc86f38d952786c6d696c79']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='channel_count', node_name=node2_name, value=decode_value(top_level_unique_values_dict['4e07408562bedb8b60ce05c1decfe3ad']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='compression', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='compression', node_name=node2_name, value=decode_value(top_level_unique_values_dict['807a829ccfd554bfa3cf894d87867d49']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='storage_type', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='storage_type', node_name=node2_name, value=decode_value(top_level_unique_values_dict['091107e90ce8dd540a200a9f3008899b']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='pixel_aspect_ratio', node_name=node2_name, value=decode_value(top_level_unique_values_dict['d0ff5974b6aa52cf562bea5921840c03']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='pixel_aspect_ratio', node_name=node2_name, value=decode_value(top_level_unique_values_dict['d0ff5974b6aa52cf562bea5921840c03']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='data_window', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='data_window', node_name=node2_name, value=decode_value(top_level_unique_values_dict['2bcec31b332bfa463a18dc2359198044']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='display_window', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='display_window', node_name=node2_name, value=decode_value(top_level_unique_values_dict['2bcec31b332bfa463a18dc2359198044']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='time_code', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='time_code', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='software', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='software', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='owner', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='owner', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='chromaticities', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='chromaticities', node_name=node2_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='custom_attributes', node_name=node2_name, value=decode_value(top_level_unique_values_dict['c89a148be40e6752261e3038609a4b68']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='custom_attributes', node_name=node2_name, value=decode_value(top_level_unique_values_dict['ed57209caebbe4fb2578abccc45f90d4']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='channel_R', node_name=node2_name, value=decode_value(top_level_unique_values_dict['2944ef3782940e5281bec8e45f2467a0']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='channel_G', node_name=node2_name, value=decode_value(top_level_unique_values_dict['23dbbe1dea7ab07d47b188f253871b9e']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='channel_B', node_name=node2_name, value=decode_value(top_level_unique_values_dict['7b9483876b05e12b5452b017e3766f5a']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node2_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node2_name, value=decode_value(top_level_unique_values_dict['b5bea41b6c623f7c09f1bf24dcae58eb']), initial_setup=True, is_output=True))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node2_name, value=decode_value(top_level_unique_values_dict['474544569e68d8e78bbd824fbdd1ab03']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='result_details', node_name=node2_name, value=decode_value(top_level_unique_values_dict['474544569e68d8e78bbd824fbdd1ab03']), initial_setup=True, is_output=True))
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node3_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='text', node_name=node3_name, value=decode_value(top_level_unique_values_dict['121e1fb4b42f8e1352ecedf718da96eb']), initial_setup=True, is_output=True))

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
    parser.add_argument('--path', dest='path', default=None, help='New parameter')
    args = parser.parse_args()
    flow_input = {}
    if args.json_input is not None:
        flow_input = json.loads(args.json_input)
    if args.json_input is None:
        if 'Start Flow' not in flow_input:
            flow_input['Start Flow'] = {}
        if args.exec_out is not None:
            flow_input['Start Flow']['exec_out'] = args.exec_out
        if args.path is not None:
            flow_input['Start Flow']['path'] = args.path
    executor = LocalWorkflowExecutor.from_cli_args(args, skip_library_loading=True, workflows_to_register=[__file__])
    workflow_output = execute_workflow(input=flow_input, workflow_executor=executor)
    print(workflow_output)
