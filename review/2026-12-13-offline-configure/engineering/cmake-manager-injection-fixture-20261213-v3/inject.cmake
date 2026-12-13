execute_process(COMMAND /review/python-dispatch -m idf_component_manager.prepare_components
 "--project_dir=${ROOT}" "--lock_path=${ROOT}/dependencies.lock"
 "--sdkconfig_json_file=${ROOT}/build/config/sdkconfig.json" "--interface_version=4"
 prepare_dependencies "--local_components_list_file=${ROOT}/build/local.yml"
 "--managed_components_list_file=${ROOT}/build/managed.cmake"
 RESULT_VARIABLE rc)
if(NOT rc EQUAL 0)
 message(FATAL_ERROR "Manager child exit ${rc}")
endif()

execute_process(COMMAND /review/python-dispatch -m idf_component_manager.prepare_components
 "--project_dir=${ROOT}" "--lock_path=${ROOT}/dependencies.lock"
 "--sdkconfig_json_file=${ROOT}/build/config/sdkconfig.json" "--interface_version=4"
 inject_requirements "--idf_path=/root/.cache/esphome/idf/frameworks/5.5.6"
 "--build_dir=${ROOT}/build" "--component_requires_file=${ROOT}/build/requirements.cmake"
 RESULT_VARIABLE rc)
if(NOT rc EQUAL 0)
 message(FATAL_ERROR "Inject child exit ${rc}")
endif()
