# /// script
# dependencies = []
# 
# [tool.griptape-nodes]
# name = "test_startflow_parameter_name"
# schema_version = "0.21.0"
# engine_version_created_with = "0.116.0"
# node_libraries_referenced = [["Griptape Nodes Library", "0.92.0"]]
# node_types_used = [["Griptape Nodes Library", "EndFlow"], ["Griptape Nodes Library", "StartFlow"]]
# is_griptape_provided = false
# is_template = false
# is_internal = false
# creation_date = 2026-12-07T15:02:30.326071Z
# last_modified_date = 2026-12-07T15:08:01.384642Z
# workflow_shape = "{\"inputs\":{\"Start Flow\":{\"exec_out\":{\"name\":\"exec_out\",\"tooltip\":\"Connection to the next node in the execution chain\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":false,\"mode_allowed_output\":true,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Flow Out\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"input_test_image\":{\"name\":\"input_test_image\",\"tooltip\":\"New parameter\",\"type\":\"ImageArtifact\",\"input_types\":[\"ImageArtifact\",\"ImageUrlArtifact\"],\"output_type\":\"ImageArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"hide\":false,\"display_name\":\"input test image\",\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"input_test_video\":{\"name\":\"input_test_video\",\"tooltip\":\"Enter VideoArtifact for input_test_video. Accepts: VideoArtifact, VideoUrlArtifact.\",\"type\":\"VideoArtifact\",\"input_types\":[\"VideoArtifact\",\"VideoUrlArtifact\"],\"output_type\":\"VideoArtifact\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"input test video\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"input_test_sequence\":{\"name\":\"input_test_sequence\",\"tooltip\":\"Enter Sequence for input_test_sequence.\",\"type\":\"Sequence\",\"input_types\":[\"Sequence\"],\"output_type\":\"Sequence\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"input_test_sequence\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"thisinputshouldhavespaces\":{\"name\":\"thisinputshouldhavespaces\",\"tooltip\":\"New parameter\",\"type\":\"ImageArtifact\",\"input_types\":[\"ImageArtifact\",\"ImageUrlArtifact\"],\"output_type\":\"ImageArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"the is a test\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null}}},\"outputs\":{\"End Flow\":{\"exec_in\":{\"name\":\"exec_in\",\"tooltip\":\"Control path when the flow completed successfully\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Succeeded\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"failed\":{\"name\":\"failed\",\"tooltip\":\"Control path when the flow failed\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Failed\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"was_successful\":{\"name\":\"was_successful\",\"tooltip\":\"Indicates whether it completed without errors.\",\"type\":\"bool\",\"input_types\":[\"bool\"],\"output_type\":\"bool\",\"default_value\":false,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"result_details\":{\"name\":\"result_details\",\"tooltip\":\"Details about the operation result\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"Details about the completion or failure will be shown here.\"},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"input_test_image\":{\"name\":\"input_test_image\",\"tooltip\":\"New parameter\",\"type\":\"ImageArtifact\",\"input_types\":[\"ImageArtifact\",\"ImageUrlArtifact\"],\"output_type\":\"ImageArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"hide\":false,\"display_name\":\"input test image\",\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"input_test_video\":{\"name\":\"input_test_video\",\"tooltip\":\"New parameter\",\"type\":\"VideoArtifact\",\"input_types\":[\"VideoArtifact\",\"VideoUrlArtifact\"],\"output_type\":\"VideoArtifact\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"input test video\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"input_test_sequence\":{\"name\":\"input_test_sequence\",\"tooltip\":\"New parameter\",\"type\":\"Sequence\",\"input_types\":[\"Sequence\"],\"output_type\":\"Sequence\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"input_test_sequence\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":\"\",\"parent_element_name\":null},\"thisinputshouldhavespaces\":{\"name\":\"thisinputshouldhavespaces\",\"tooltip\":\"Enter ImageArtifact for thisinputshouldhavespaces. Accepts: ImageArtifact, ImageUrlArtifact.\",\"type\":\"ImageArtifact\",\"input_types\":[\"ImageArtifact\",\"ImageUrlArtifact\"],\"output_type\":\"ImageArtifact\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"is_custom\":true,\"is_user_added\":true,\"display_name\":\"the is a test\",\"multiline\":false,\"markdown\":false,\"step\":1},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null}}}}"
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
from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
from griptape_nodes.retained_mode.events.library_events import RegisterLibraryFromFileRequest
from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, AlterParameterDetailsRequest, SetParameterValueRequest
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes.serialization.values import decode_value
from typing import Any

async def build_workflow() -> None:
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='Griptape Nodes Library', perform_discovery_if_not_found=True))
    # Every unique parameter value, stored once and keyed by a hash of its content.
    # Values that aren't plain data carry a '$type' naming their class; decode_value rebuilds them.
    top_level_unique_values_dict = {'12ae32cb1ec02d01eda3581b127c1fee': '', 'fcbcf165908dd18a9e49f7ff27810176': False}
    # Create the Flow, then do work within it as context.
    flow0_name = (await GriptapeNodes.ahandle_request(CreateFlowRequest(parent_flow_name=None, flow_name='ControlFlow_1', metadata={}))).flow_name
    with GriptapeNodes.ContextManager().flow(flow0_name):
        node0_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='StartFlow', specific_library_name='Griptape Nodes Library', node_name='Start Flow', metadata={'position': {'x': 750, 'y': 441.6666666666667}, 'tempId': 'placing-1796655753234-p2mbas', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the start of a workflow and pass parameters into the flow', 'display_name': 'Start Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'StartFlow', 'showaddparameter': True, 'size': {'width': 604, 'height': 437}}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_image', default_value='', tooltip='New parameter', type='ImageArtifact', input_types=['ImageArtifact', 'ImageUrlArtifact'], output_type='ImageArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'hide': False, 'display_name': 'input test image', 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_video', tooltip='Enter VideoArtifact for input_test_video. Accepts: VideoArtifact, VideoUrlArtifact.', type='VideoArtifact', input_types=['VideoArtifact', 'VideoUrlArtifact'], output_type='VideoArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'input test video', 'multiline': False, 'markdown': False, 'step': 1}, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_sequence', tooltip='Enter Sequence for input_test_sequence.', type='Sequence', input_types=['Sequence'], output_type='Sequence', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'input_test_sequence', 'multiline': False, 'markdown': False, 'step': 1}, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='thisinputshouldhavespaces', default_value='', tooltip='New parameter', type='ImageArtifact', input_types=['ImageArtifact', 'ImageUrlArtifact'], output_type='ImageArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'the is a test', 'multiline': False, 'markdown': False, 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
        node1_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='EndFlow', specific_library_name='Griptape Nodes Library', node_name='End Flow', metadata={'position': {'x': 1742.48143555629, 'y': 453.66666666666674}, 'tempId': 'placing-1796655846335-jjd5n', 'library_node_metadata': {'category': 'workflows', 'description': 'Define the end of a workflow and return parameters from the flow', 'display_name': 'End Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'EndFlow', 'showaddparameter': True, 'size': {'width': 613, 'height': 590}}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_image', default_value='', tooltip='New parameter', type='ImageArtifact', input_types=['ImageArtifact', 'ImageUrlArtifact'], output_type='ImageArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'hide': False, 'display_name': 'input test image', 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_video', default_value='', tooltip='New parameter', type='VideoArtifact', input_types=['VideoArtifact', 'VideoUrlArtifact'], output_type='VideoArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'input test video', 'multiline': False, 'markdown': False, 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='input_test_sequence', default_value='', tooltip='New parameter', type='Sequence', input_types=['Sequence'], output_type='Sequence', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'input_test_sequence', 'multiline': False, 'markdown': False, 'step': 1}, parent_container_name='', traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='thisinputshouldhavespaces', tooltip='Enter ImageArtifact for thisinputshouldhavespaces. Accepts: ImageArtifact, ImageUrlArtifact.', type='ImageArtifact', input_types=['ImageArtifact', 'ImageUrlArtifact'], output_type='ImageArtifact', ui_options={'is_custom': True, 'is_user_added': True, 'display_name': 'the is a test', 'multiline': False, 'markdown': False, 'step': 1}, traits=[], initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='exec_out', target_node_name=node1_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='input_test_image', target_node_name=node1_name, target_parameter_name='input_test_image', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='input_test_video', target_node_name=node1_name, target_parameter_name='input_test_video', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='input_test_sequence', target_node_name=node1_name, target_parameter_name='input_test_sequence', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='thisinputshouldhavespaces', target_node_name=node1_name, target_parameter_name='thisinputshouldhavespaces', initial_setup=True))
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='input_test_image', node_name=node0_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='thisinputshouldhavespaces', node_name=node0_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node1_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='input_test_image', node_name=node1_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='input_test_video', node_name=node1_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='input_test_sequence', node_name=node1_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))

def execute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    return asyncio.run(aexecute_workflow(input=input, workflow_executor=workflow_executor, **kwargs))

async def aexecute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    if workflow_executor is None:
        workflow_executor = LocalWorkflowExecutor(skip_library_loading=True, workflows_to_register=[__file__], **kwargs)
    async with workflow_executor as executor:
        GriptapeNodes.ContextManager().push_workflow(file_path=__file__)
        await build_workflow()
        await executor.arun(flow_input=input, **kwargs)
    return executor.output

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    LocalWorkflowExecutor.add_cli_arguments(parser)
    parser.add_argument('--json-input', default=None, help='JSON string containing parameter values. Takes precedence over individual parameter arguments if provided.')
    parser.add_argument('--exec_out', dest='exec_out', default=None, help='Connection to the next node in the execution chain')
    parser.add_argument('--input_test_image', dest='input_test_image', default=None, help='New parameter')
    parser.add_argument('--input_test_video', dest='input_test_video', default=None, help='Enter VideoArtifact for input_test_video. Accepts: VideoArtifact, VideoUrlArtifact.')
    parser.add_argument('--input_test_sequence', dest='input_test_sequence', default=None, help='Enter Sequence for input_test_sequence.')
    parser.add_argument('--thisinputshouldhavespaces', dest='thisinputshouldhavespaces', default=None, help='New parameter')
    args = parser.parse_args()
    flow_input = {}
    if args.json_input is not None:
        flow_input = json.loads(args.json_input)
    if args.json_input is None:
        if 'Start Flow' not in flow_input:
            flow_input['Start Flow'] = {}
        if args.exec_out is not None:
            flow_input['Start Flow']['exec_out'] = args.exec_out
        if args.input_test_image is not None:
            flow_input['Start Flow']['input_test_image'] = args.input_test_image
        if args.input_test_video is not None:
            flow_input['Start Flow']['input_test_video'] = args.input_test_video
        if args.input_test_sequence is not None:
            flow_input['Start Flow']['input_test_sequence'] = args.input_test_sequence
        if args.thisinputshouldhavespaces is not None:
            flow_input['Start Flow']['thisinputshouldhavespaces'] = args.thisinputshouldhavespaces
    executor = LocalWorkflowExecutor.from_cli_args(args, skip_library_loading=True, workflows_to_register=[__file__])
    workflow_output = execute_workflow(input=flow_input, workflow_executor=executor)
    print(workflow_output)
