import re
import sys

from torchaudio.functional import forced_align

sys.path.extend(['.', '..'])

from utils.java_parser import (
    parse_fields_from_class_code,
    parse_param_declaration_from_method_code,
    parse_identifier_in_method_body
)
from utils.output_analyzer import focal_imports, junit_imports
from utils.prompt_formats.extend_postfix import *
import javalang.tree as ast
import javalang.parse as parse
from utils.shell_extractor import extract_test_shell
from utils.d4j_utils import find_test_class

focal_method_key = "source:source_method_code_format"
focal_method_name_key = "source:source_method_name"
focal_method_signature_key = "source:source_method_signature"
focal_method_docstring_key = "source:source_method_docstring"
focal_method_param_key = "source:source_method_parameters"
focal_method_return_type_key = "source:source_return_type"
focal_class_other_methods_key = "source:source_other_method_signature"
focal_class_fields_key = "source_class_fields"
focal_class_constructor_key = "content:source_class_constructors"
focal_class_name_key = "content:source_class_name"
focal_class_code_key = "content:source_class_code_format"
focal_class_docstring_key = "content:source_class_docstring"
source_method_type_constructor_key = "content:parameter_class_constructors"
source_method_return_type_constructor_key = "content:return_type_class_constructors"
source_method_parameter_key = "content:parameter_list"
parameter_classes_key = "content:parameter_class_signature"
source_method_signature_key = "source:source_method_signature"
source_class_imports_key = "content:source_class_code_imports"
project_name_key = 'extra:project_name'


# source_method_type_constructor_key = 'parameterClassConstructors'
# focal_method_key = "sourceMethodCodeFormat"
# focal_class_fields_key = "sourceClassFields"
# focal_method_name_key = "sourceMethodName"
# focal_method_signature_key = "sourceMethodSignature"
# focal_class_other_methods_key = "sourceOtherMethodSignature"
# focal_class_constructor_key = "sourceClassConstructors"
# focal_class_name_key = "sourceClassName"
# focal_class_code_key = "sourceClassCodeFormat"
# source_method_paramter_key = "parameterList"
# parameter_classes_key = "parameterClassSignatureList"
# source_method_signature_key = "sourceMethodSignature"
# source_class_imports_key = "sourceClassImports"


class PromptFormatter():

    def __init__(self):
        self.init_prompt = None
        self.generation_post_fix = None

    def base_prompt(self, formatting, focal_method):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the method that you are going to test.\n"
            prompt += "```\n" + focal_method + "\n```\n"
        elif formatting == 'comment':
            prompt += ("```\n"
                       "// The following code is the method that you are going to test.\n")
            prompt += focal_method + '\n'
        return prompt

    def base_prompt_for_fuse(self, formatting, docstring, with_code):
        prompt = ''
        if formatting == "natural":
            prompt += "Here are the information the method you are going to test.\n"
            prompt += "```\n" + docstring + "\n```\n"
        elif formatting == 'comment':

            prompt += "The following is the information of the method that you are going to test.\n"
            if not with_code:
                prompt += "\n```\n"
            prompt += docstring + '\n'
        return prompt
    def base_prompt_new(self, formatting, docstring, with_code):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the docstring that describes the method you are going to test.\n"
            prompt += "```\n" + docstring + "\n```\n"
        elif formatting == 'comment':
            if not with_code:
                prompt += "```\n"
            prompt += "// The following is the docstring of the method that you are going to test.\n"
            prompt +=  docstring + '\n'
        return prompt

    def base_prompt_requirement(self, formatting, docstring, with_code, io_pair=None):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the requirement and specification of the method to be implemented and you should write tests based on these information.\n"
            prompt += "```\n" + docstring + "\n```\n"
        elif formatting == 'comment':
            if not with_code:
                prompt += "```\n"
            prompt += "// The following is the requirement and specification of the method to be implemented and you should write tests based on these information.\n"
            if io_pair is None:
                prompt += docstring
            else:
                prompt += docstring
                prompt += f"Example Input-Output Pair:\n"
                prompt += f"- Input:\n"
                for inp in io_pair['Input']:
                    prompt += f"  - {inp}: {io_pair['Input'][inp]}\n"
                prompt += f"- Output:\n"
                for out in io_pair['Output']:
                    prompt += f"  - {out}: {io_pair['Output'][out]}\n"
            prompt += "\n"
        return prompt

    def base_prompt_fault_model(self, formatting, docstring, with_code, io_pair=None):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the requirement and specification of the method to be implemented.\n"
            prompt += "```\n" + docstring + "\n```\n"
        elif formatting == 'comment':
            if not with_code:
                prompt += "```\n"
            prompt += "// The following is the requirement and specification of the method to be implemented.\n"
            if io_pair is None:
                prompt +=  docstring
            else:
                prompt += docstring
                prompt += f"Example Input-Output Pair:\n"
                prompt += f"- Input:\n"
                for inp in io_pair['Input']:
                    prompt += f"  - {inp}: {io_pair['Input'][inp]}\n"
                prompt += f"- Output:\n"
                for out in io_pair['Output']:
                    prompt += f"  - {out}: {io_pair['Output'][out]}\n"
            prompt += "\n"
        return prompt

    def base_prompt_generate_focal(self, formatting, docstring):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the docstring that describes the method you are going to implement.\n"
            prompt += "```\n" + docstring + "\n```\n"
        elif formatting == 'comment':
            prompt += ("```\n"
                       "// The following is the docstring of the method that you are going to implement.\n")
            prompt +=  docstring + '\n'
        return prompt

    def base_prompt_with_generated_focal(self, formatting, generated_focal, with_docstring):
        code_block = re.findall(r'```java(.*?)```', generated_focal, re.DOTALL)
        if not code_block:
            code_block = re.findall(r'```(.*?)```', generated_focal, re.DOTALL)
        if not code_block:
            code_block = generated_focal
        else:
            if len(code_block) > 0:
                code_block = '\n'.join(code_block)
            else:
                code_block = code_block[0]

        prompt = ''
        if with_docstring:
            if formatting == "natural":
                prompt += "This is the the method that implemented the docstring described above and you need to test it.\n"
                prompt += "```\n" + code_block+ "\n```\n"
            elif formatting == 'comment':
                prompt += "// The following is the method that implemented the docstring described above and you need to test it.\n"
                prompt +=  code_block + '\n'
        else:
            if formatting == "natural":
                prompt += "This is the the method that you are going to test.\n"
                prompt += "```\n" + code_block+ "\n```\n"
            elif formatting == 'comment':
                prompt += ("```\n"
                           "// The following is the method that you are going to test.\n")
                prompt +=  code_block + '\n'
        return prompt

    def base_prompt_summarize(self, formatting, focal_method):
        prompt = ''
        if formatting == "natural":
            prompt += "This is the method that you are going to summarize.\n"
            prompt += "```\n" + focal_method + "\n```\n"
        elif formatting == 'comment':
            prompt += ("```\n"
                       "// The following code is the method that you are going to summarize.\n")
            prompt += focal_method + '\n'
        return prompt

    def cot_base_prompt(self, focal_method):
        prompt = 'Here is a function written in Java:\n```java\n'
        prompt += "public boolean looksLikeOption(final String trigger) {\n    if (checkForOption != null) {\n        // this is a reentrant call\n        return !checkForOption.equals(trigger);\n    }\n    checkForOption = trigger;\n    try {\n        for (final Iterator i = prefixes.iterator(); i.hasNext(); ) {\n            final String prefix = (String) i.next();\n            if (trigger.startsWith(prefix)) {\n                if (getCurrentOption().canProcess(this, trigger) || getCurrentOption().findOption(trigger) != null) {\n                    return true;\n                }\n            }\n        }\n        return false;\n    } finally {\n        checkForOption = null;\n    }\n}\n"
        prompt += '\n```\n'
        prompt += 'Please finish the following tasks:\n1. Understand the functionality of the function, 2. Summarize its branches, and 3. Give an example as "input-output" pair for each branch.\n'
        prompt += 'Please keep your answer in 200 words.'

    def get_fault_model(self, fault_model, formatting="natural"):
        return f"//The target fault model your test cases should detect:\nName: {fault_model['name']}\nDescription: {fault_model['description']}\n"

    def get_focal_method_name(self, focal_method_name, formatting="natural"):
        rt = ''
        if formatting == "natural":
            rt += "The method name is `%s`.\n" % focal_method_name
        elif formatting == "comment":
            rt += "\n// The method name is:\n%s\n" % focal_method_name
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_focal_method_signature(self, focal_method_signature, formatting="natural"):
        rt = ''
        if formatting == "natural":
            rt += "The full method signature is `%s`.\n" % focal_method_signature
        elif formatting == "comment":
            rt += "\n// The full method signature is:\n%s\n" % focal_method_signature
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_parameters(self, param_names, formatting="natural"):
        '''
        add parameter names into the prompt
        :param param_names: parameter names
        :param formatting: natural or comment
        :return: constructed prompt component
        '''
        if formatting == "natural":
            rt = ''
            if len(param_names) == 1:
                rt += 'The parameter of the method is `%s`.\n' % param_names[0]
                pass
            elif len(param_names) != 0:
                rt += 'There are %d parameters in the method, namely %s.\n' % (
                    len(param_names),
                    ', '.join([
                        '`' + param_str + '`' for param_str in param_names
                    ])
                )
        elif formatting == "comment":
            rt = ''
            if len(param_names) != 0:
                # Parameters
                rt += '\n// The parameter of the method:\n'
                rt += '\n'.join(param_names) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_return_type(self, return_type, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if return_type != '':
                rt += "The return type of the method is `%s`.\n" % return_type
        elif formatting == "comment":
            if return_type != '':
                rt += '\n// The return type of the method:\n' + return_type + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_parameter_class_constructors(self, param_class_constructors, formatting="natural"):
        rt = ''
        param_class_constructors = list(set(param_class_constructors))
        if len(param_class_constructors) == 1:
            if '|' in param_class_constructors[0]:
                param_class_constructors = param_class_constructors[0].split('|')
        if formatting == "natural":
            if len(param_class_constructors) != 0:
                if len(param_class_constructors) == 1:
                    rt += "The constructor of the class to which the parameters of the method belong is:`%s`\n" % \
                          param_class_constructors[0]
                else:
                    rt += ("The constructors of the class to which the parameters of the method belong are:\n"
                           "```\n"
                           "%s\n```\n ") % ('\n'.join(param_class_constructors))
        elif formatting == "comment":
            if len(param_class_constructors) != 0:
                rt += "\n// The constructor of the class to which the parameters of the method belong:\n" + '\n'.join(
                    param_class_constructors) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_return_type_constructors(self, return_type_class_constructors, formatting="natural"):
        rt = ''
        return_type_class_constructors = list(set(return_type_class_constructors))
        if len(return_type_class_constructors) == 1:
            if '|' in return_type_class_constructors[0]:
                return_type_class_constructors = return_type_class_constructors[0].split('|')
        if formatting == "natural":
            if len(return_type_class_constructors) != 0:
                if len(return_type_class_constructors) == 1:
                    rt += "The constructor of the class to which the return type of the method belongs is:`%s`\n" % \
                          return_type_class_constructors[0]
                else:
                    rt += ("The constructors of the class to which the return type of the method belong are:\n"
                           "```\n"
                           "%s\n```\n ") % ('\n'.join(return_type_class_constructors))
        elif formatting == "comment":
            if len(return_type_class_constructors) != 0:
                rt += "\n// The constructor of the class to which the return type of the method belong:\n" + '\n'.join(
                    return_type_class_constructors) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_parameter_classes(self, param_classes, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if len(param_classes) != 0:
                if len(param_classes) == 1:
                    rt += 'The parameters come from class `%s`.\n' % param_classes[0]
                else:
                    rt += 'The parameters come from classes : %s.\n' % (
                        ', '.join([
                            '`' + class_sig + '`' for class_sig in param_classes
                        ])
                    )
        elif formatting == "comment":
            if len(param_classes) != 0:
                rt += '\n// The parameters come from:\n' + '\n'.join(param_classes) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_focal_class_name(self, focal_class_signature, formatting='natural'):
        prompt = ''
        if formatting == 'natural':
            # Focal Class Constructor
            prompt += "The focal method belongs to the class `%s` .\n" % (focal_class_signature)
            pass
        elif formatting == 'comment':
            prompt += "\n// The method belongs to the class:\n%s\n" % focal_class_signature
            pass
        return prompt

    def get_focal_class_constructor(self, focal_class_constructor, focal_class_signature, formatting="natural"):
        # Focal Class Constructor
        rt = ''
        if formatting == "natural":
            if len(focal_class_constructor) > 1:
                rt += "The focal method belongs to the class `%s`, and the constructors are:\n```\n %s \n```\n" % (
                    focal_class_signature, '\n'.join(focal_class_constructor))
            elif len(focal_class_constructor) == 1:
                rt += "The focal method belongs to the class `%s`, and the constructor is `%s`\n" % (
                    focal_class_signature, '\n'.join(focal_class_constructor))
        elif formatting == "comment":
            rt += "\n// The method belongs to the class:\n%s\n" % focal_class_signature
            # Focal Class Constructor
            if len(focal_class_constructor) != 0:
                rt += '\n// Constructor:\n'
                rt += '\n'.join(focal_class_constructor) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_focal_class_field(self, focal_class_fields, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if len(focal_class_fields) != 0:
                if isinstance(focal_class_fields[0], dict):
                    focal_class_fields = [x['declaration_text'] for x in focal_class_fields]
                if len(focal_class_fields) == 1:
                    rt += 'This is the field defined in the class: `%s`.\n' % (
                        '\n'.join(focal_class_fields))
                    pass
                else:
                    rt += "These are the fields defined in the class:\n```\n%s\n```\n" % (
                        '\n'.join(focal_class_fields))
                    pass
        elif formatting == "comment":
            # Focal class fields
            if len(focal_class_fields) != 0:
                rt += '\n// Fields\n'
                if isinstance(focal_class_fields[0], dict):
                    focal_class_fields = [x['declaration_text'] for x in focal_class_fields]
                rt += '\n'.join(focal_class_fields) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_focal_imports(self, focal_class_imports, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if len(focal_class_imports) != 0:
                rt += "Available test or utility related imports:\n```\n%s\n```\n" % (
                    '\n'.join(focal_class_imports))
        elif formatting == "comment":
            if len(focal_class_imports) != 0:
                rt += '\n// Available test or utility related imports:\n'
                rt += '\n'.join(focal_class_imports) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_available_imports(self, available_imports, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if len(available_imports) != 0:
                rt += "Available imports within the project:\n```\n%s\n```\n" % (
                    '\n'.join(available_imports))
        elif formatting == "comment":
            if len(available_imports) != 0:
                rt += '\n// Available imports within the project:\n'
                rt += '\n'.join(available_imports) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_focal_class_other_method(self, focal_class_other_methods, formatting="natural"):
        rt = ''
        if formatting == "natural":
            if len(focal_class_other_methods) != 0:
                if len(focal_class_other_methods) == 1:
                    rt += 'This is the method defined in the class: `%s`\n' % focal_class_other_methods[
                        0].strip()
                    pass
                else:
                    rt += "These are the methods defined in the class :\n```\n%s\n```\n" % (
                        '\n'.join(focal_class_other_methods))
        elif formatting == "comment":
            # Focal Class other methods
            if len(focal_class_other_methods) != 0:
                rt += '\n// Other methods in the same class:\n'
                rt += '\n'.join(focal_class_other_methods) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def get_example_tests(self, tests, formatting="natural", few_shot_examples=1, triggered_test=None, not_triggered=True, force_no_triggered=False):
        rt = ''

        if not_triggered:
            # remove all triggered test text from test text
            triggered_test_list = []
            for triggered in triggered_test:
                triggered_test_list.extend(triggered_test[triggered])
            test_text = [test['method_text'] for test in tests if test['method_name'] not in triggered_test_list]
            if len(test_text) > 0:
                test_text = test_text[:few_shot_examples]
            else:
                if force_no_triggered:
                    return rt
                test_text = [test['method_text'] for test in tests[:few_shot_examples]]

        else:
            test_text = [test['method_text'] for test in tests[:few_shot_examples]]

        if formatting == "natural":
            if len(tests) != 0:
                rt += "Here are some example tests for understanding the expected behavior of the method, remember that you should not include this example as part of the unit test you write:\n```\n%s\n```\n" % '\n'.join(test_text)
        elif formatting == "comment":
            if len(tests) != 0:
                rt += '\n// Example tests for understanding the expected behavior of the method, remember that you should not include this example as part of the unit test you write:\n'
                rt += '\n'.join(test_text) + '\n'
        else:
            raise NotImplementedError("UNKNOWN FORMATTING.")
        return rt

    def is_method_public(self, java_code):
        # Parse the Java code
        java_code = 'class Test {\n' + java_code.replace('\r\n', '\n\n') + '\n}'
        tree = parse.parse(java_code)

        # Search for the method
        for path, node in tree.filter(ast.MethodDeclaration):
            if node:
                for modifier in node.modifiers:
                    if modifier == 'public':
                        return True
                    elif modifier in ['private', 'protected']:
                        return False
        return False
        # raise ValueError(f"No method found with the name '{method_name}'")

    def apply_format_summarize(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.summarization_prompt

        prompt += self.base_prompt_summarize(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        if advanced_analysis:
            if is_base:
                if base_cot:
                    if corrected_code:
                        prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
                    else:
                        prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
                else:
                    prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
            else:
                prompt += BasicModel.advanced_summarization_post_fix
        else:
            prompt += BasicModel.summarization_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_requirement(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.requirement_prompt

        prompt += self.base_prompt_summarize(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.requirement_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_test_case(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False,
                               with_code=False, fault_model=None):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.test_case_prompt

        prompt += self.base_prompt_fault_model(formatting, data['generated_requirement'], with_code, io_pair=data['generated_io_pair'])

        prompt += self.get_fault_model(fault_model, formatting)

        prompt += "\nOther information related to this method:"

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)


        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        # if ignore_feature != 'no_class_fields':
        #     prompt += self.get_focal_class_field(focal_class_fields, formatting)
        #     pass
        # if ignore_feature != 'no_class_other_methods':
        #     prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
        #     pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.test_case_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_refined_test_case(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False,
                               with_code=False, fault_model=None):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_parameter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.test_case_prompt

        prompt += self.base_prompt_fault_model(formatting, data['generated_requirement'], with_code, io_pair=data['generated_io_pair'])

        # prompt += self.get_fault_model(fault_model, formatting)

        prompt += "\nOther information related to this method:"

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)


        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        # if ignore_feature != 'no_class_fields':
        #     prompt += self.get_focal_class_field(focal_class_fields, formatting)
        #     pass
        # if ignore_feature != 'no_class_other_methods':
        #     prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
        #     pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.test_case_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_io_pair(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False, with_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.io_pair_prompt

        prompt += self.base_prompt_fault_model(formatting, data['generated_requirement'], with_code)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)


        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        # if ignore_feature != 'no_class_other_methods':
        #     prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
        #     pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.io_pair_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_fault_model(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False, with_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.fault_model_prompt

        # prompt += self.base_prompt_summarize(formatting, focal_method)
        prompt += self.base_prompt_fault_model(formatting, data['generated_requirement'], with_code)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)


        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        # prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # # 这里如果不需要constructor，需要把class name拿出来
        # if ignore_feature != 'no_class_constructor':
        #     prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
        #     pass
        # else:
        #     prompt += self.get_focal_class_name(focal_class_signature, formatting)
        #
        # if ignore_feature != 'no_class_fields':
        #     prompt += self.get_focal_class_field(focal_class_fields, formatting)
        #     pass
        # if ignore_feature != 'no_class_other_methods':
        #     prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
        #     pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.fault_model_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_refine_fault_model(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                               project_name="", advanced_analysis=False, is_base=False, base_cot=False, corrected_code=False, with_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.fault_model_prompt

        # prompt += self.base_prompt_summarize(formatting, focal_method)
        prompt += self.base_prompt_fault_model(formatting, data['generated_requirement'], with_code)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)


        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # # 这里如果不需要constructor，需要把class name拿出来
        # if ignore_feature != 'no_class_constructor':
        #     prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
        #     pass
        # else:
        #     prompt += self.get_focal_class_name(focal_class_signature, formatting)
        #
        # if ignore_feature != 'no_class_fields':
        #     prompt += self.get_focal_class_field(focal_class_fields, formatting)
        #     pass
        # if ignore_feature != 'no_class_other_methods':
        #     prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
        #     pass

        if formatting == 'comment':
            prompt += '\n```\n'
        # if advanced_analysis:
        #     if is_base:
        #         if base_cot:
        #             if corrected_code:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot_code
        #             else:
        #                 prompt += BasicModel.advanced_summarization_post_fix_base_model_cot
        #         else:
        #             prompt += BasicModel.advanced_summarization_post_fix_base_model_non_cot
        #     else:
        #         prompt += BasicModel.advanced_summarization_post_fix
        # else:
        prompt += BasicModel.fault_model_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt


    def apply_format_for_focal_gen(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                     project_name="", min_test_num=None, with_examples=False, with_code=False, with_docstring=True, with_cot=False, few_shot_examples=1):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.generate_focal_prompt

        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        if with_docstring:
            prompt += self.base_prompt_generate_focal(formatting, data['generated_docstring'])

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'], formatting, few_shot_examples)

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'

        if with_cot:
            if min_test_num is not None:
                prompt += BasicModel.generation_post_fix_with_min_test_num_and_cot(min_test_num)
            else:
                prompt += BasicModel.generation_post_fix_with_cot
        else:
            if min_test_num is not None:
                prompt += BasicModel.generation_post_fix_with_min_test_num(min_test_num)
            else:
                prompt += BasicModel.generate_focal_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_for_fuse(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                     project_name="", min_test_num=None, with_examples=False, with_code=False, with_generated_focal=False, with_docstring=True, with_cot=False, few_shot_examples=1):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = ''

        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        if with_docstring:
            prompt += self.base_prompt_for_fuse(formatting, data['generated_docstring'], with_code)

        if with_generated_focal:
            prompt += self.base_prompt_with_generated_focal(formatting, data['generated_focal'], with_docstring)


        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'], formatting, few_shot_examples)

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'

        # if with_cot:
        #     if min_test_num is not None:
        #         prompt += BasicModel.generation_post_fix_with_min_test_num_and_cot(min_test_num)
        #     else:
        #         prompt += BasicModel.generation_post_fix_with_cot
        # else:
        #     if min_test_num is not None:
        #         prompt += BasicModel.generation_post_fix_with_min_test_num(min_test_num)
        #     else:
        #         prompt += BasicModel.generation_post_fix
        # if strategy == "extend":
        #     extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
        #     prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_docstring(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                     project_name="", min_test_num=None, with_examples=False, with_code=False, with_generated_focal=False,
                     with_docstring=True, with_cot=False, few_shot_examples=1, force_no_triggered=False, for_seq_score=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)
        if for_seq_score:
            prompt = BasicModel.init_prompt_for_seq_score
        else:
            prompt = BasicModel.init_prompt

        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        if with_docstring:
            prompt += self.base_prompt_new(formatting, data['generated_docstring'], with_code)

        if with_generated_focal:
            prompt += self.base_prompt_with_generated_focal(formatting, data['generated_focal'], with_docstring)


        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'],
                                             formatting,
                                             few_shot_examples,
                                             data['triggered_test_functions'],
                                             force_no_triggered=force_no_triggered)

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'

        if for_seq_score:
            prompt += BasicModel.generation_post_fix_for_seq_score

        else:
            if with_cot:
                if min_test_num is not None:
                    prompt += BasicModel.generation_post_fix_with_min_test_num_and_cot(min_test_num)
                else:
                    prompt += BasicModel.generation_post_fix_with_cot

            else:
                if min_test_num is not None:
                    prompt += BasicModel.generation_post_fix_with_min_test_num(min_test_num)
                else:
                    prompt += BasicModel.generation_post_fix
            if strategy == "extend":
                extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
                prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_requirement(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                     project_name="", min_test_num=None, with_examples=False, with_code=False, with_generated_focal=False,
                     with_requirement=True, with_cot=False, few_shot_examples=1, force_no_triggered=False, for_seq_score=False,
                                      focal_imports=None, available_imports=None, io_pair=None, test_cases=None, fault_model=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)
        if for_seq_score:
            prompt = BasicModel.init_prompt_for_seq_score
        elif fault_model:
            prompt = BasicModel.TDD_init_prompt_with_fault_model
        elif focal_imports is not None and available_imports is not None and test_cases is None:
            prompt = BasicModel.TDD_init_prompt_with_imports
        elif focal_imports is not None and available_imports is not None and test_cases is not None:
            prompt = BasicModel.TDD_init_prompt_with_imports_and_tests
        else:
            prompt = BasicModel.TDD_init_prompt

        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        if with_requirement:
            prompt += self.base_prompt_requirement(formatting, data['generated_requirement'], with_code, io_pair)

        if with_generated_focal:
            prompt += self.base_prompt_with_generated_focal(formatting, data['generated_focal'], with_requirement)


        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if focal_imports:
            prompt += self.get_focal_imports(focal_imports, formatting)
        if available_imports:
            prompt += self.get_available_imports(available_imports, formatting)

        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'],
                                             formatting,
                                             few_shot_examples,
                                             data['triggered_test_functions'],
                                             force_no_triggered=force_no_triggered)
        if test_cases:
            prompt += """\n// Here is the JSON array containing the test cases you need to implement for the method introduced above: \n\n"""
            prompt += test_cases
        if fault_model:
            prompt += """\n// Fault model that describes potential bug pattern in actual method implementation: \n"""
            prompt += fault_model
        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'

        # if for_seq_score:
        #     prompt += BasicModel.generation_post_fix_for_seq_score
        #
        # else:
        #     if with_cot:
        #         if min_test_num is not None:
        #             prompt += BasicModel.generation_post_fix_with_min_test_num_and_cot(min_test_num)
        #         else:
        #             prompt += BasicModel.generation_post_fix_with_cot
        #
        #     else:
        #         if min_test_num is not None:
        #             prompt += BasicModel.generation_post_fix_with_min_test_num(min_test_num)
        #         else:
        #             prompt += BasicModel.generation_post_fix
        #     if strategy == "extend":
        #         extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
        #         prompt += extend_postfix
        if test_cases is not None:
            prompt += BasicModel.TDD_test_case_generation_post_fix
        elif fault_model:
            prompt += BasicModel.TDD_generation_post_fix_with_fault_model
        else:
            prompt += BasicModel.TDD_generation_post_fix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_docstring_cot(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                                    project_name="", min_test_num=None, with_examples=False, with_code=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        prompt += self.base_prompt_new(formatting, data['generated_docstring'])

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'], formatting)
        # else:
        #     raise ValueError("No test cases found in the data.")

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'
        if min_test_num is not None:
            prompt += BasicModel.generation_post_fix_with_min_test_num_and_cot(min_test_num)
        else:
            prompt += BasicModel.generation_post_fix_with_cot
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_generated_focal(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                                    project_name="", min_test_num=None):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        # prompt += self.base_prompt_new(formatting, data['generated_docstring'])

        prompt += self.base_prompt(formatting, data['generated_focal_method'])

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'
        if min_test_num is not None:
            prompt += BasicModel.generation_post_fix_with_min_test_num(min_test_num)
        else:
            prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_err_msg(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                                          project_name="", min_test_num=None, with_examples=False, few_shot_examples=1, force_no_triggered=False,
                                  with_code=False, with_docstring=True, with_cot=False):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt_with_err

        # prompt += self.base_prompt_new(formatting, data['generated_docstring'])


        if with_code:
            prompt += self.base_prompt(formatting, focal_method)

        if with_docstring:
            prompt += self.base_prompt_new(formatting, data['generated_docstring'], with_code)

        prompt += self.get_focal_method_signature(focal_method_signature, formatting)

        prompt += self.get_focal_method_name(data[focal_method_name_key], formatting)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        prompt += self.get_return_type(data[focal_method_return_type_key], formatting)
        prompt += self.get_return_type_constructors(data[source_method_return_type_constructor_key], formatting)

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass
        if data['invoking_test_cases'] and with_examples:
            prompt += self.get_example_tests(data['invoking_test_cases'],
                                             formatting,
                                             few_shot_examples,
                                             data['triggered_test_functions'],
                                             force_no_triggered=force_no_triggered)

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.middle_prompt_with_err
        prompt += data['generated_test']
        prompt += '\n'
        if data['compiled']:
            if min_test_num is not None:
                prompt += BasicModel.generation_post_fix_with_min_test_num_compiled(min_test_num)
            else:
                prompt += BasicModel.generation_post_fix
        else:
            prompt += BasicModel.compile_err_prompt
            prompt += data['compile_err_msg'] + '\n'
            if min_test_num is not None:
                if with_cot:
                    prompt += BasicModel.generation_post_fix_with_min_test_num_compile_failed_cot(min_test_num)
                else:
                    prompt += BasicModel.generation_post_fix_with_min_test_num_compile_failed(min_test_num)
            else:
                if with_cot:
                    prompt += BasicModel.generation_post_fix_compile_failed_cot
                else:
                    prompt += BasicModel.generation_post_fix_compile_failed

        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format(self, data, model_name, strategy='generation', formatting="natural", ignore_feature="constructed",
                     project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_list = data[focal_method_param_key]
        # parameters = data[source_method_paramter_key]
        parameters = [name for type, name in param_list]
        param_types = [type for type, name in param_list]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            if len(param_types) == 0:
                print(focal_method)
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += self.base_prompt(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_remove_redundant_info(self, data, model_name, strategy='generation', formatting="natural",
                                           ignore_feature="constructed",
                                           project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)
        used_identifiers = parse_identifier_in_method_body(focal_method)
        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)

        if len(focal_class_fields) != 0:
            used_fields = []
            for field in focal_class_fields:
                if field['field_name'] in used_identifiers:
                    used_fields.append(field)
            focal_class_fields = pickle.loads(pickle.dumps(used_fields))

        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []

        if len(focal_class_other_methods) != 0:
            used_focal_other_methods = []
            for focal_class_method in focal_class_other_methods:
                decl_lines = focal_class_method.split('\n')
                decl_line = ''
                if len(decl_lines) > 1:
                    for cur_line in decl_lines:
                        if cur_line.startswith('@'):
                            continue
                        else:
                            decl_line = cur_line
                            break
                    pass
                else:
                    decl_line = decl_lines[0]
                method_name = decl_line.split('(')[0].split(' ')[-1]
                if method_name in used_identifiers:
                    used_focal_other_methods.append(focal_class_method)
                pass
            focal_class_other_methods = pickle.loads(pickle.dumps(used_focal_other_methods))

        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += self.base_prompt(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        # if ignore_feature == "constructed":
        #     prompt = self.get_constructed_prompt(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class":
        #     prompt = self.get_ablation_prompt_no_class_fields(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param":
        #     prompt = self.get_ablation_prompt_no_param(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_param_constructor":
        #     prompt = self.get_ablation_prompt_no_param_constructor(data, formatting=formatting, strategy=strategy)
        # elif ignore_feature == "no_class_constructor":
        #     prompt = self.get_ablation_prompt_no_class_constructor(data, formatting=formatting, strategy=strategy)

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_CoT_first_round(self, data, model_name):
        focal_method = data[focal_method_key]
        if 'deepseek' in model_name.lower():
            BasicModel = DeepSeek_Coder_Chat()
        elif 'phind' in model_name.lower():
            BasicModel = Phind_Chat()
        elif 'codellama' in model_name.lower():
            BasicModel = CodeLlama_Chat()
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        conversations = []
        conversations.append({
            'role': 'system',
            'message': 'Your task is to write unit tests to check the correctness of a method.'
        })
        conversations.append({
            'role': 'init_user',
            'message': "Here is a method written in Java: \n```java\n public boolean looksLikeOption(final String trigger) {\n    if (checkForOption != null) {\n        // this is a reentrant call\n        return !checkForOption.equals(trigger);\n    }\n    checkForOption = trigger;\n    try {\n        for (final Iterator i = prefixes.iterator(); i.hasNext(); ) {\n            final String prefix = (String) i.next();\n            if (trigger.startsWith(prefix)) {\n                if (getCurrentOption().canProcess(this, trigger) || getCurrentOption().findOption(trigger) != null) {\n                    return true;\n                }\n            }\n        }\n        return false;\n    } finally {\n        checkForOption = null;\n    }\n}\n```\n"
                       "Please do the following:\n"
                       "1. Understand its functionality,\n"
                       "2. Summarize its branches and \n"
                       "3. give an example of input-output expectation for each branch. \n"
                       "Please keep your answer in 200 words."
        })
        conversations.append({
            'role': "init_response",
            'message': "This Java method, looksLikeOption, checks if a given string (trigger) resembles an option based on certain prefixes and conditions:\n"
                       "\n1. Functionality: The method iterates over a collection of prefixes. If trigger starts with any of these prefixes and either getCurrentOption().canProcess(this, trigger) returns true or getCurrentOption().findOption(trigger) is not null, the method returns true. Otherwise, it returns false.\n"
                       "2. Branches:\n"
                       "   - Branch 1: checkForOption != null - This is a reentrant call, and the function returns the negation of the comparison between checkForOption and trigger.\n"
                       "   - Branch 2: trigger.startsWith(prefix) - If trigger starts with a prefix.\n"
                       "   - Branch 3: getCurrentOption().canProcess(this, trigger) or getCurrentOption().findOption(trigger) != null - If the current option can process the trigger or finds an option for the trigger.\n"
                       "\n3. Input-Output Expectations:\n"
                       "   - Branch 1: Input: trigger = \"option1\", checkForOption = \"option2\"; Output: true\n"
                       "   - Branch 2: Input: trigger = \"opt1\", prefixes = [\"opt\", \"cmd\"]; Output: Depends on the result of getCurrentOption() methods.\n"
                       "   - Branch 3: Input: trigger = \"opt1\", getCurrentOption().canProcess(this, \"opt1\") = true; Output: true\n"
                       "\nThe actual output for Branch 2 and Branch 3 would depend on the implementation of getCurrentOption() and its methods.\n"
        })

        conversations.append({
            "role": 'user',
            "message": f"Here is a method written in Java: \n```java\n {focal_method} \n```\n"
                       "Please do the following:\n"
                       "1. Understand its functionality,\n"
                       "2. Summarize its branches and \n"
                       "3. give an example of input-output expectation for each branch. \n"
                       "Please keep your answer in 200 words."
        })
        conversations.append({
            "role": 'assistant',
            "message": None
        })

        prompt = BasicModel.apply_chat(conversations)
        return self.is_method_public(focal_method), prompt

    def apply_format_focal_at_end(self, data, model_name, strategy='generation', formatting="natural",
                                  ignore_feature="constructed",
                                  project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        # prompt += '\n```\n'
        prompt += "Your Task is to write some unit tests, and the method you are going to test is at the end of the instruction.\n```\n"

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        prompt += "\n// The following code is the method that you are going to test.\n"
        prompt += focal_method + '\n'
        prompt += self.get_parameters(parameters, formatting)
        prompt += self.get_parameter_classes(parameter_classes, formatting)
        prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)

        if formatting == 'comment':
            prompt += '\n```\n'

        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_AutoCoT(self, data, model_name, strategy='extend', formatting="comment",
                             ignore_feature="full",
                             project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += "Your Task is to write some unit tests, and the method you are going to test is at the end of the instruction.\n```\n"

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        prompt += "\n// The following code is the method that you are going to test.\n"
        prompt += focal_method + '\n'
        prompt += self.get_parameters(parameters, formatting)
        prompt += self.get_parameter_classes(parameter_classes, formatting)
        prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)

        if formatting == 'comment':
            prompt += '\n```\n'

        prompt += BasicModel.autoCoT_postfix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_focal_at_end_improve_instruction(self, data, model_name, strategy='generation',
                                                      formatting="natural",
                                                      ignore_feature="constructed",
                                                      project_name=""):
        def _parse_header(method_code:str):
            tree = parse.parse(f"class Test {{\n{method_code}\n}}")
            for path, node in tree.filter(ast.MethodDeclaration):
                return node.modifiers
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_method_name = data[focal_method_name_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []




        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        # prompt += '\n```\n'
        prompt += "Your Task is to write some unit tests, and the method you are going to test is at the end of the instruction. Followed by a few instruction on generating high quality unit tests.\n```\n"

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        prompt += "\n// The following code is the method that you are going to test.\n"
        prompt += focal_method + '\n'
        prompt += self.get_parameters(parameters, formatting)
        prompt += self.get_parameter_classes(parameter_classes, formatting)
        prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)

        if formatting == 'comment':
            prompt += '\n```\n'

        prompt += (
            f"Please first analyze the branches of the source method `{data[focal_method_name_key]}`.\n Then write some unit tests to cover these branches. "
            f"Please make sure that the unit tests cover as many branches of method `{focal_method_name}` as possible, and you can flexibly use Mocks and perform appropriate initialization as neede for testsing. ")
        if 'content:callee_signature' in data.keys() and len(data['content:callee_signature']) != 0:
            callee_names = [''.join(x.split('(')[:-1]).split('#')[-1] for x in data['content:callee_signature']]
            prompt += " For example, you can selectively handle the following method invocation using Mockito framework: " + ', '.join(
                callee_names) + ". "
        header = _parse_header(focal_method)
        if 'static' in header:
            focal_method_invocation = f"\nYou need to use `{focal_class_name}.{focal_method_name}` to invoke the method `{focal_method_name}`."
        else:
            focal_method_invocation = f"\nYou need to first create an object instance of the class `{focal_class_name}`, such as `{focal_class_name.lower()}`, and then use `{focal_class_name.lower()}.{focal_method_name}` to invoke the method `{focal_method_name}`."
        prompt += (
            f"{focal_method_invocation}\n"
            f"You also need to pay attention to distinguishing the scope modifiers to avoid directly calling `private/protected` methods and to avoid incorrectly calling `static` methods. \n"
            f"Please wrap the unit tests in one class.\n")

        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_focal_between_fields_and_other_methods(self, data, model_name, strategy='generation',
                                                            formatting="natural",
                                                            ignore_feature="constructed",
                                                            project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt
        prompt += "Your Task is to write some unit tests, and the method you are going to test is listed between the class fireds and class other methods in the instuction.\n```\n"
        # prompt += '\n```\n'
        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass

        prompt += "\n// The following code is the method that you are going to test.\n"
        prompt += focal_method + '\n'
        prompt += self.get_parameters(parameters, formatting)
        prompt += self.get_parameter_classes(parameter_classes, formatting)
        prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)

        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_focal_after_constructor(self, data, model_name, strategy='generation', formatting="natural",
                                             ignore_feature="constructed",
                                             project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt
        prompt += "Your Task is to write some unit tests, and the method you are going to test is listed after the constructor of the class it bleongs.\n```\n"
        prompt += '\n```\n'
        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        prompt += "\n// The following code is the method that you are going to test.\n"
        prompt += focal_method + '\n'
        prompt += self.get_parameters(parameters, formatting)
        prompt += self.get_parameter_classes(parameter_classes, formatting)
        prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass

        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_with_shell(self, data, model_name, strategy='generation', formatting="natural",
                                ignore_feature="constructed",
                                project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += self.base_prompt(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = '\n```java\n' + data['test_shell']
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_switch_fields_and_other_methods(self, data, model_name, strategy='generation',
                                                     formatting="natural", ignore_feature="constructed",
                                                     project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        elif 'gemma' in model_name.lower():
            BasicModel = Gemma

        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += self.base_prompt(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        prompt += '\n'

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass

        if formatting == 'comment':
            prompt += '\n```\n'
        prompt += BasicModel.generation_post_fix
        if strategy == "extend":
            extend_postfix = add_class_delc_d4j(focal_class_signature, focal_class_imports)
            prompt += extend_postfix

        return self.is_method_public(focal_method), prompt

    def apply_format_shell_in_prompt_Eval(self, data, model_name,
                                          strategy='generation', formatting="comment",
                                          ignore_feature="constructed",
                                          project_name=""):
        focal_method = data[focal_method_key]
        focal_class_name = data[focal_class_name_key]
        focal_class = data[focal_class_code_key]
        focal_method_signature = data[focal_method_signature_key]
        focal_class_signature = '.'.join(focal_method_signature.split('#')[:2])
        focal_class_imports = data[source_class_imports_key]

        param_dict = parse_param_declaration_from_method_code(focal_method)
        # parameters = data[source_method_paramter_key]
        parameters = [k for k, v in param_dict.items()]
        param_types = [v for k, v in param_dict.items()]
        collected_parameter_classes = list(set([
            item.split('|')[0].replace('#', '.') for item in data[parameter_classes_key]
        ]))
        parameter_classes = []
        if len(collected_parameter_classes) == 0 and len(param_types) != 0:
            parameter_classes = pickle.loads(pickle.dumps(param_types))
        elif len(collected_parameter_classes) != 0:
            assert len(param_types) != 0
            for type in param_types:
                found = False
                for class_sig in collected_parameter_classes:
                    class_sig = class_sig.strip()
                    if class_sig.endswith('.' + type):
                        parameter_classes.append(class_sig)
                        found = True
                        break
                if not found:
                    parameter_classes.append(type)

        focal_class_fields = [x.strip() for x in data[
            focal_class_fields_key]] if focal_class_fields_key in data.keys() else parse_fields_from_class_code(
            focal_class)
        focal_class_other_methods = [x.strip() for x in data[
            focal_class_other_methods_key]] if focal_class_other_methods_key in data.keys() else []
        focal_class_constructor = [x.strip() for x in
                                   data[
                                       focal_class_constructor_key]] if focal_class_constructor_key in data.keys() else ""

        source_method_parameter_class_constructors = [x.strip() for x in data[
            source_method_type_constructor_key]] if source_method_type_constructor_key in data.keys() else []

        BasicModel = None
        if 'deepseek' in model_name.lower():
            BasicModel = Deepseek
        elif 'phind' in model_name.lower():
            BasicModel = Phind
        elif 'codellama' in model_name.lower():
            BasicModel = Codellama
        elif 'starchat' in model_name.lower():
            BasicModel = Starchat
        elif 'wizardcoder' in model_name.lower():
            BasicModel = Wizardcoder
        elif 'chatgpt' in model_name.lower():
            BasicModel = ChatGPT
        else:
            raise NotImplementedError("The model %s is not implemented yet, please check." % model_name)

        prompt = BasicModel.init_prompt

        prompt += self.base_prompt(formatting, focal_method)

        if ignore_feature != 'no_param':
            prompt += self.get_parameters(parameters, formatting)
            prompt += self.get_parameter_classes(parameter_classes, formatting)
            pass

        if ignore_feature != 'no_param_constructor' and ignore_feature != 'no_param':
            prompt += self.get_parameter_class_constructors(source_method_parameter_class_constructors, formatting)
            pass

        # 这里如果不需要constructor，需要把class name拿出来
        if ignore_feature != 'no_class_constructor':
            prompt += self.get_focal_class_constructor(focal_class_constructor, focal_class_signature, formatting)
            pass
        else:
            prompt += self.get_focal_class_name(focal_class_signature, formatting)

        if ignore_feature != 'no_class_fields':
            prompt += self.get_focal_class_field(focal_class_fields, formatting)
            pass
        if ignore_feature != 'no_class_other_methods':
            prompt += self.get_focal_class_other_method(focal_class_other_methods, formatting)
            pass

        prompt += "\n\n// Given the Following test class:\n"

        bug_id = '_'.join(data[project_name_key].split('_')[:2])
        focal_class_sig = '.'.join(data[source_method_signature_key].split('#')[:2])
        src_file, test_file = find_test_class(bug_id, focal_class_sig)
        is_junit3 = False
        if test_file:
            with open(test_file, 'r', encoding='utf-8') as reader:
                test_class_code = reader.read()
                imports = parse_import_stmts_from_file_code(test_class_code)
                for imp in imports:
                    if 'junit.framework' in imp:
                        is_junit3 = True
                        break
                prompt += extract_test_shell(test_class_code, data[focal_class_name_key]) + '\n```\n'
            pass
        else:
            # imports from focal class
            if len(focal_class_imports) != 0:
                prompt += '\n'.join(focal_class_imports) + '\n'
                prompt += '\n'.join(junit_imports) + '\n'
            # imports from pre-defined imports
            else:
                prompt += '\n'.join(focal_imports)
            prompt += 'import {}'.format('.'.join(focal_class_signature.split('.')[:-1]) + '.*;\n')
            prompt += f'public class {focal_class_name}Tests {{\n\t\n}}\n```\n'
            pass

        prompt += BasicModel.generation_post_fix.format(3 if is_junit3 else 4)
        return self.is_method_public(focal_method), prompt


from abc import abstractmethod


class BasicModel():
    @abstractmethod
    def apply_chat(self, conversation):
        pass


class Deepseek():
    init_prompt = "You are an AI programming assistant, utilizing the DeepSeek Coder model, developed by DeepSeek Company, and you only answer questions related to computer science. For politically sensitive questions, security and privacy issues, and other non-computer science questions, you will refuse to answer.\n" + '### Instruction:\n'
    generation_post_fix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage.\n### Response:"
    autoCoT_postfix = "Your task is to write unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Let’s first understand the problem and devise a plan to solve the problem. Then, let’s carry out the plan and solve the problem step by step.\n### Response:"


class Codellama():
    init_prompt = "[INST] Your task is to write unit tests to check the correctness of a method.\n"
    generation_post_fix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage. Please ensure that the output format is in Markdown. [/INST] "
    autoCoT_postfix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage. Let’s first understand the problem and devise a plan to solve the problem. Then, let’s carry out the plan and solve the problem step by step. Please ensure that the output format is in Markdown. [/INST] "


class Phind():
    init_prompt = "### System Prompt\nYou are an intelligent programming assistant.\n\n" + '### User Message:\n'
    generation_post_fix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage.\n\n### Assistant:"
    autoCoT_postfix = "Your task is to write unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Let’s first understand the problem and devise a plan to solve the problem. Then, let’s carry out the plan and solve the problem step by step.\n### Assistant:"


class Starchat():
    init_prompt = "<|system|>\nYou are an intelligent programming assistant.<|end|>\n<|user|>\n"
    generation_post_fix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage.<|end|>\n<|assistant|>"


class Wizardcoder():
    init_prompt = "Below is an instruction that describes a task. Write a response that appropriately completes the request.\n\n" + '### Instruction:\n'
    generation_post_fix = "Please write some unit tests in Java 11 and JUnit 4 with maximizing both branch and line coverage.\n\n### Response:"


class ChatGPT():
    init_prompt = 'You are a professional who writes Java test methods. Please help me write some unit tests in java language, details are listed below: \n\n'
    TDD_init_prompt = "You are a professional Java engineer focused on Test-Driven Development; Based on the requirement and information provided below, write unit tests that thoroughly validate the functionality of the method that will be implemented later based on the given requirement and the tests you generate.\n\n"
    TDD_init_prompt_with_fault_model = (
        "You are a professional Java engineer focused on Test-Driven Development; "
        "Based on the requirement and information provided below, write unit tests that thoroughly "
        "validate the functionality of the method that will be implemented later based on the given "
        "requirement and the tests you generate. Additionally, you are provided with fault models that describes "
        "potential bug patterns that might be contained in the future implementation of this method. "
        "Make sure the test cases you design covers all of these fault models and any potential bug might happen in future implementations. \n\n"
    )
    TDD_generation_post_fix_with_fault_model = (
        "Please output unit tests in Java 11 and Junit 4 that targets the given method specification "
        "and with maximizing both branch and line coverage. Your test cases should cover all of the "
        "potential fault models we listed and any other bugs that might happen in actual implementation of the method. "
        "Please ensure that the output is contained in a Markdown-formatted Java code block, and no explanations "
        "or non-test code should be included.")

    TDD_init_prompt_with_imports = (
        "You are a professional Java engineer focused on Test-Driven Development; "
        "Based on the requirement and information provided below, write unit tests that thoroughly validate "
        "the functionality of the method that will be implemented later based on the given requirement and the tests you generate. "
        "The import statements we listed below will be provided with your tests; do not duplicate them. "
        "You may add additional imports only when strictly necessary; avoid excessive or unnecessary external dependencies.\n\n"
    )

    # TDD_init_prompt_with_imports_and_tests = (
    #     "You are a professional Java engineer who converts structured test designs into compilable, runnable unit tests.\n"
    #     "You will receive: "
    #     "(1) a method specification and relevant metadata; "
    #     "(2) additional class/method context (e.g., fields, available constructors for parameters and return types, and any required test-time imports); and "
    #     "(3) a JSON array of test cases with the schema [{\"name\",\"input\",\"oracles\",\"rationale\"}, ...].\n"
    #     "Generate Java test code that implements these tests exactly as specified, preserving their intent and semantics. "
    #     "Further transformation instructions will follow after the method information and the JSON array of test cases.\n\n"
    # )
    TDD_init_prompt_with_imports_and_tests = (
        "You are a professional Java engineer who converts structured test designs into compilable, runnable unit tests.\n"
        "You will receive: "
        "(1) a method specification and relevant metadata; "
        "(2) additional class/method context (e.g., fields, available constructors for parameters and return types, and any required test-time imports); and "
        "(3) a JSON array of test cases with the schema [{\"name\",\"input\",\"oracles\",\"rationale\"}, ...].\n"
        "Generate Java test code that implements these tests exactly as specified, preserving their intent and semantics. \n"
        "The import statements we listed below will be provided with your tests; do not duplicate them. "
        "You may add additional imports only when strictly necessary; avoid excessive or unnecessary external dependencies.\n\n"
    )
    # TDD_test_case_generation_post_fix = ("Please translate the test cases we provided above into correct, compiling Java test code in Java 11 and Junit 4 "
    #                                      "with all the necessary parts included (imports, test class declaration, etc.). Please ensure that the output "
    #                            "is contained in a Markdown-formatted Java code block, and no explanations or non-test code should be included.")

    TDD_test_case_generation_post_fix = (
        "### Output Instructions\n"
        "- All tests should be implemented using Java 11 and JUnit 4\n"
        "- Output **one** fenced code block labeled `java` containing a single **compilable** test class; no extra text.\n"
        "- We will provide some imports; **do not duplicate** them. Add only **necessary** additional imports.\n"
        "- Name the class `<TargetClass>_<methodName>_Tests`.\n"
        "- Create one `@Test` method **per test object** in the given order; the method name must be exactly the test's `name`.\n"
        "- If object setup from a natural-language description is ambiguous, implement the **most reasonable** construction with public APIs. If still unclear, annotate with `@Ignore(\"Requires clarification\")` but keep code compilable.\n"
        "- If two test cases share the same functionality and testing purpose, remove one.\n"
        "- If two test cases have same name but different functionality, rename one of them.\n"
        "\n"
        "### Mapping Inputs\n"
        "- `input` maps parameter names to values.\n"
        "- **Primitives/Strings**: use Java literals with correct escaping.\n"
        "- **Objects/complex**: translate the natural-language description (type + key properties/setup) into concrete construction (constructors/setters/builders/minimal setup). If a constructor is explicitly provided in the method info, use it; otherwise choose a reasonable public constructor.\n"
        "\n"
        "### Implementing Oracles (multiple per test allowed)\n"
        "- Iterate `oracles` in order:\n"
        "  * `kind = \"return\"`: call the method, capture the result, assert against `expect`; honor `comparator`/`normalization` if present.\n"
        "  * `kind = \"exception\"`: assert the specified exception is thrown; if `messageContains` exists, also assert the message contains the substring.\n"
        "  * `kind = \"postState\"`: call the method, then assert mutated parameter(s) match the expected post-state.\n"
        "  * `kind = \"relation\"`: perform the primary and followup calls from the provided inputs, then assert the stated relation; honor comparator/normalization hints if provided.\n"
        "- Implement comparators/normalization **as appropriate** using core JUnit 4/Java (e.g., equals, deep/sequence equality, approx with tolerance, contains, normalization before compare).\n"
        "\n"
        "### Test Method Structure\n"
        "1) **Arrange** inputs (literals directly; construct objects from descriptions).\n"
        "2) **Act** (single call for return/exception/postState; two calls for relation).\n"
        "3) **Assert** per oracle, in order.\n"
        "\n"
        "### General Rules\n"
        "- Properly escape Java string literals.\n"
        "- Ensure determinism (no randomness, time, or environment dependencies unless specified).\n"
        "- Output **only** the Java source code in a single fenced block: ```java ... ```\n"
    )

    init_prompt_for_seq_score = 'You are a professional who writes Java test methods. Please help me write unit test cases in java language, details are listed below: \n\n'
    init_prompt_with_err = 'You are a professional who writes Java test methods. For java method with details listed below:\n\n.'
    middle_prompt_with_err = 'You wrote the following tests:\n\n'
    compile_err_prompt = 'However, these test failed to compile due with the following errors:\n\n'
    generate_focal_prompt = 'You are a professional who writes Java test methods. Please help me write a method in java language, details are listed below: \n\n'
    summarization_prompt = 'You are professional java developer, please help me identify the intention and functionality of the method detailed below. \n\n'
    summarization_post_fix = 'Please provide a formal docstring that identifies the functionality and intention of the given method. Please avoid directly quoting from the focal method code as it might be buggy and output only the docstring.\n\n'
    advanced_summarization_post_fix = """Please provide a formal docstring that identifies the functionality and **intended requirement** of the given method. To do this, first perform a critical analysis from the perspective of an expert software engineer auditing for quality and correctness. Your analysis must identify two types of potential issues:
1.  **Logical Mistakes:** Scrutinize the algorithm's logic. Based on the method's name and context, does its implementation correctly achieve its apparent goal, or are there logical flaws that would produce an incorrect result even on a "happy path"?
2.  **Robustness Omissions:** Check for missing but necessary steps that production-quality code would include. This includes, but is not limited to, input validation (e.g., null checks, boundary conditions), proper error handling, and necessary data sanitization or escaping.
Make sure to clearly write out your analysis. Based on this two-part analysis, the docstring you provide should describe the requirement for a **correct and robust** version of the method, capturing the developer's likely intent. Please avoid directly quoting from the focal method code, as it might be buggy, and output the docstring wrapped between ```java and ```."""
    requirement_prompt = 'You are a senior Java API writer; read the provided Java code and produce an implementation-agnostic, method-level, detailed requirement that states what the method must do, its inputs, return value, and any exceptions—without quoting the code, referencing class/member names, or hinting at implementation details.\n\n'
    requirement_post_fix = """Provide a requirement that describes the intended functionality of the given code in details. Start the requirement with: “Write a Java method that …” and clearly state what the method should do in detail. Do NOT include any implementation details or hints—assume no one knows how it will be implemented. Use exactly the following format and wrap the entire requirement in a fenced Java markdown code block (```java ... ```):

Write a Java method that …
Parameters:
- param1 — describe this parameter and its expected validity (e.g., nullability, range, units)
(repeat for each parameter)
Return:
- describe the return value and its meaning
Exceptions:
- name and the condition under which it is thrown (if applicable)"""

    fault_model_prompt = ("You are a senior Java developer specializing in Test-Driven Development. "
                          "Before writing any tests, analyze the specification below and list a "
                          "comprehensive set of distinct, high-level “fault models” (plausible "
                          "bug patterns). A “fault model” is a general, implementation-agnostic "
                          "description of a likely bug pattern stated at a conceptual level. Keep "
                          "them broad and orthogonal. Your output should follow the expected "
                          "output format given below. Do NOT write code, examples, triggers, "
                          "or test oracles.\n\n")
    fault_model_post_fix  = """**OUTPUT REQUIREMENTS — FOLLOW EXACTLY**:
- Return **STRICT JSON only**: a single JSON array `[...]` of objects (multiple items).
- Each object must have **exactly two keys**: `"name"` and `"description"`.
- **No other keys**, no trailing commas, no comments, no extra text.
- Keep the `"description"` abstract and general (no concrete inputs, triggers, or oracles).
- Ensure items are **mutually non-overlapping**; split multi-faceted ideas into separate entries.
- Generate as many items as you deem necessary to comprehensively cover the specification. The list below suggests possible scopes to consider, but your fault models **are not limited to**, nor must they **cover all** of them:
    • Contracts & Validation — Preconditions, postconditions, invariants, and required exceptions.  
    • Boundaries & Ranges — Min/max, off-by-one, empties/singletons, degenerate shapes; numeric and size limits.  
    • Serialization/Framing & Formatting — Output structure, ordering, delimiters, quoting/framing of fields/attributes.  
    • Encoding & Escaping — Context-appropriate character encoding/escaping and decoding across sinks/contexts.  
    • Normalization, Unicode & Locale — Whitespace/case/path/Unicode normalization; preservation; locale-dependent behavior.  
    • State, Lifecycle & Caching — Object/state transitions, immutability, aliasing, caching staleness, singleton/lifetime.  
    • Time & Clocks — Time arithmetic and sources: zones/DST, wall-clock vs monotonic assumptions.  
    • Concurrency & Ordering — Atomicity, visibility, happens-before ordering; determinism under interleavings.  
    • Resources & Environment — Files/streams/handles, configuration, environment assumptions, determinism of dependencies.  
    • Performance & Scalability — Algorithmic blowups, memory/time regressions on large or adversarial inputs.  
    • API & Data-Structure Contracts — Equality/ordering/hash/iteration contracts; serialization/back-compat semantics.  
    • Semantic Properties (Metamorphic/Algebraic) — Idempotence, commutativity, associativity, inverse/round-trip relations.

**Expected Output Format:**
```json
[
  { "name": "Fault model 1 name", "description": "Description of fault model 1" },
  { "name": "Fault model 2 name", "description": "Description of fault model 2" },
  ...
]
```

**Now output ONLY the final JSON array for your fault models.**
"""
    io_pair_prompt = "You are a senior Java engineer with deep expertise in Test-Driven Development (TDD). Before implementing anything, produce one small, canonical reference input–output pair that anchors the core behavior described in the specification below. The example must be clear, unambiguous, and something you are highly confident is correct.\n\n"
    io_pair_post_fix = """**OUTPUT REQUIREMENTS — FOLLOW EXACTLY**:
- Return **STRICT JSON only**: emit a single **JSON object** inside one fenced JSON code block (```json ... ```). **No text outside the fence.**
- The object must have **exactly two keys**: "Input" and "Output".
- "Input" MUST be a **JSON object** mapping each **parameter name** to its value. Prefer the **method signature** names; if unavailable, use "arg1", "arg2", ...
- "Output" MUST be a **JSON object**:
  - For methods that **return** a value: include exactly one key "return" whose value is the expected result.
  - For **void / in-place mutation** methods: include one or more keys named after the **mutated parameters**, each mapped to its **post-call** value.
- For all values field inside the `"Input"` and `"Output"` JSON, use **Java-style code literals/declarations represented as JSON strings** (i.e., the Java expression is inside quotes):
  - **Primitives:** use Java literal strings (e.g., `"\"Hello\""`, `"42"`, `"true"`, `"3.14f"`, `"2.0d"`).
  - **Objects:**
    - If the specification provides constructors for that type, select the most appropriate one and use it to form a **constructor call** that fully instantiates the object with all required parameters (e.g., `\"new URL(\\\"https://example.com\\\")\"`, `\"new String(\\\"abc\\\")\"`).
    - If no constructor is specified but the type is a standard or well-known Java class, choose the most plausible public **constructor call** and include all required initialization arguments.
    - If no constructor is specified and the type appears user-defined or otherwise ambiguous, make a well-reasoned best guess for the **constructor call** based on typical Java conventions and include all required initialization arguments.
  - **Collections/arrays:** valid Java expressions as strings (e.g., `"new String[] {\\\"a\\\", \\\"b\\\"}"`, `"new ArrayList<>(Arrays.asList(\\\"a\\\", \\\"b\\\"))"`).
- Provide a **single, general, canonical** example illustrating the core functionality (not exhaustive or adversarial).
- Ensure all quotes and backslashes are correctly **JSON-escaped** inside strings.
- **No other keys**, no trailing commas, no comments, no extra text.

**Expected Output Format (returning method):**
```json
{
  "Input": {
    "paramName1": "<Java literal or constructor for paramName1>",
    "paramName2": "<Java literal or constructor for paramName2>",
    ...
  },
  "Output": {
    "return": "<Java literal or constructor for expected return value>"
  }
}
````

**Expected Output Format (void / in-place mutation):**

```json
{
  "Input": {
    "paramName1": "<initial Java value (literal or constructor) before call>",
    "paramName2": "<other Java value (literal or constructor) before call>",
    ...
  },
  "Output": {
    "paramName1": "<post-call Java value (literal or constructor) if mutated>",
    "paramName2": "<post-call Java value (literal or constructor) if mutated>",
    ...
  }
}
```

**Now output ONLY the fenced JSON object containing the input-output pair for the given specification".**
"""
    # test_case_prompt = (
    #     "You are a senior Java engineer with deep expertise in Test-Driven Development (TDD). "
    #     "Design as many test cases as necessary to thoroughly exercise the single provided fault model "
    #     "against the given method specification. Exactly one fault model will be provided; it is a general, "
    #     "implementation-agnostic description of a likely bug pattern—a conceptual way the implementation could go wrong. "
    #     "Your goal is to produce a set of test designs that would detect the presence of this fault if it exists and also "
    #     "confirm correct behavior when it is absent. "
    #     "Each test case must be clear, unambiguous, and orthogonal to the others (no overlap). "
    #     "Produce designs only: for each test, specify the concrete inputs and the oracle to assert so that the test is "
    #     "straightforward to implement later. Do not write any code. Base your designs strictly on the specification—do not "
    #     "invent undefined behavior or unspecified exceptions. Ensure determinism; avoid reliance on environment, time, or randomness. "
    #     "Cover all relevant sub-conditions and boundaries implied by the fault model. "
    #     "Detailed output guidelines will follow after the method specification and the fault model.\n\n"
    # )
    test_case_prompt = (
        "You are a senior Java engineer with deep expertise in Test-Driven Development (TDD). "
        "Your job is to design test cases based on the provided functionality specification of the method that we will implement later."
        "You will also be given a fault model, which is a general description of a likely bug pattern that may exist in the implementation of the method."
        "Your goal is to produce a set of test designs that would detect the presence of this fault. "
        "The test cases you design should be described by a clear natural language description of input and output. "

    )
    test_case_post_fix = """**OUTPUT REQUIREMENTS — FOLLOW EXACTLY**:
- OUTPUT **STRICT JSON only**: return a single JSON array `[...]` inside one fenced JSON code block (```json ... ```). **No text outside the fence.**
- The JSON array must contain **one or more** test objects.
- **Each test object must have EXACTLY these keys (no extras):** "name", "input", "oracles", "rationale".
- Ensure all strings are valid JSON strings (properly escaped). **No trailing commas. No comments. No code.**

### Field Rules
- "name": a concise, code-ready identifier to be used as the future test function name. Pattern: start with a letter; then test settings in Camel cases connected by underscore (e.g., "functionNameTest_inputSettings_returnsExpected").
- "input": a JSON object mapping **parameter names** to values.
  - For **Java primitives / simple built-ins** (int, double, boolean, String): use JSON primitives/strings (e.g., 42, true, "Hello", 3.14).
  - For **objects/complex inputs**: use a **natural-language description string** (no code) that **names the type** and summarizes **salient properties/attributes/setup** needed for the test (e.g., "Type: <FullyQualifiedClass>; Properties: <k=v,...>; Structure: <brief description>").
- "oracles": a **non-empty array** of oracle objects (allowing **multiple oracles per test** if needed).
  - Each oracle object must have two keys: "kind" and "expect", plus optional comparator/hints.:
    - "kind": one of ["return","exception","postState","relation"].
    - "expect": shaped according to "kind" (see templates below).
    - Optional "comparator" and hints:
      * "comparator": one of ["equals","deepEquals","sequenceEquals","approx","contains","sameNormalized"] **or a clear NL label if another comparator is more appropriate**.
      * "tolerance": required only if comparator="approx" (e.g., "1e-9").
      * "normalization": optional array (e.g., ["NFC","trim","collapseSpaces","caseSensitive:false"]).
- "rationale": one sentence on why this test exposes the fault or preserves intended behavior.

### Coverage Expectations
- Provide **as many tests as necessary** to thoroughly exercise the single provided fault model:
- Cover relevant sub-conditions and boundaries implied by the fault model. **Do not** invent behavior not stated in the specification.

### Oracle Templates (Insert **directly** as items inside the \"oracles\" array — **do not** include as any extra ```json``` blocks within your output)
- **return**
  {
    "kind": "return",
    "expect": <primitive literal OR "NL object description (type + expected properties/state)">,
    "comparator": "<optional comparator>",
    "tolerance": "<only if comparator='approx'>",
    "normalization": ["<optional hints>"]
  }

- **exception**
  {
    "kind": "exception",
    "expect": { "type": "<ExceptionClass>", "messageContains": "<optional substring>" }
  }

- **postState**
  {
    "kind": "postState",
    "expect": { "<paramName>": <primitive OR "NL object description (type + post-state)">, "...": "..." },
    "comparator": "<optional comparator>",
    "tolerance": "<only if comparator='approx'>",
    "normalization": ["<optional hints>"]
  }

- **relation**
  {
    "kind": "relation",
    "expect": {
      "primary":  { "input": { "paramName": <primitive OR "NL object desc">, "...": "..." } },
      "followup": { "input": { "paramName": <primitive OR "NL object desc">, "...": "..." } },
      "expectedRelation": "<equals|sameNormalized|lengthUnchanged|subset|commutesWith|idempotent|prefixOf|suffixOf>",
      "details": "<optional NL clarification>"
    },
    "normalization": ["<optional hints>"]
  }

**Expected Output Format (placeholders):**
```json
[
  {
    "name": "<code_ready_test_name>",
    "input": {
      "param1": <primitive literal OR "NL object description (type + key properties)">,
      "param2": <primitive literal OR "NL object description (type + key properties)">,
      ...
    },
    "oracles": [
      {<insert a complete oracle object here based on one of the templates above, must contain "kind" and "expect", plus optional fields>},
      {<insert another complete oracle object if needed following the templates above, must contain "kind" and "expect", plus optional fields>},
      ...
    ],
    "rationale": "<one-sentence justification>"
  },
  ...
]
```

**Now output ONLY the fenced JSON array containing the test objects.**"""

    advanced_summarization_post_fix_base_model_cot = """Please assume the role of an expert software engineer performing a critical code review. Your task is to produce a two-part response: first, a detailed analysis of the provided method, and second, a formal docstring that captures its intended requirement.

**Part 1: Critical Analysis**
First, provide your analysis by completing the following sections. For each point, state your findings clearly. If no issues are found in a category, you must explicitly state "No issues found."

1.  **Logical Mistakes:** Scrutinize the algorithm's logic. Based on the method's name and context, does its implementation correctly achieve its apparent goal, or are there logical flaws that would produce an incorrect result even on a "happy path"?
2.  **Robustness Omissions:** Check for missing but necessary steps that production-quality code would include. This includes, but is not limited to, input validation (e.g., null checks, boundary conditions), proper error handling, and necessary data sanitization or escaping.

**Part 2: Final Requirement Docstring**
Based *only* on the conclusions from your preceding analysis, provide a formal docstring that describes the requirement for a **correct and robust** version of the method. This docstring should capture the developer's likely intent.

Please avoid directly quoting from the focal method code, as it might be buggy, and output the final docstring wrapped between ```java ```."""

    advanced_summarization_post_fix_base_model_cot_code = """Please assume the role of an expert software engineer performing a critical code review. Your task is to produce a three-part response: a detailed analysis, a corrected implementation, and a formal docstring that captures the method's intended requirement.

**Part 1: Critical Analysis**
First, provide your analysis by completing the following sections. For each point, state your findings clearly. If no issues are found in a category, you must explicitly state "No issues found."

1.  **Logical Mistakes:** Scrutinize the algorithm's logic. Based on the method's name and context, does its implementation correctly achieve its apparent goal, or are there logical flaws that would produce an incorrect result even on a "happy path"?
2.  **Robustness Omissions:** Check for missing but necessary steps that production-quality code would include. This includes, but is not limited to, input validation (e.g., null checks, boundary conditions), proper error handling, and necessary data sanitization or escaping.
Your analysis should be very detailed and step by step for the given code, make sure you clearly write out your entire analysis.

**Part 2: Corrected Implementation**
Based on your analysis in Part 1, provide a corrected, robust implementation of the method. This code should address all identified logical mistakes and robustness omissions, wrap this code inside a single ```java ``` markdown block.

**Part 3: Final Requirement Docstring**
Based on the **corrected implementation** you provided in Part 2, write a formal docstring that accurately describes its functionality, parameters, and return values. The docstring must be wrapped between `/**` and `*/`.

Please avoid directly quoting from the original focal method code, as it might be buggy. Output the final docstring separately and make sure the docstring is the only text wrapped between /** and */"""

    advanced_summarization_post_fix_base_model_non_cot = """Please provide a formal docstring that identifies the functionality and **intended requirement** of the given method. To do this, first perform a critical analysis from the perspective of an expert software engineer auditing for quality and correctness. Your analysis must identify two types of potential issues:
1.  **Logical Mistakes:** Scrutinize the algorithm's logic. Based on the method's name and context, does its implementation correctly achieve its apparent goal, or are there logical flaws that would produce an incorrect result even on a "happy path"?
2.  **Robustness Omissions:** Check for missing but necessary steps that production-quality code would include. This includes, but is not limited to, input validation (e.g., null checks, boundary conditions), proper error handling, and necessary data sanitization or escaping.
Based on this two-part analysis, the docstring you provide should describe the requirement for a **correct and robust** version of the method, capturing the developer's likely intent. Please avoid directly quoting from the focal method code, as it might be buggy, and output only the docstring wrapped between ```java and ```."""

    TDD_generation_post_fix = "Please output unit tests in Java 11 and Junit 4 that targets the given requirement and specification with maximizing both branch and line coverage. Please ensure that the output is contained in a Markdown-formatted Java code block, and no explanations or non-test code should be included."
    generation_post_fix = "Please write some unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed."
    generate_focal_post_fix = "Please write a method in Java 11 that accurately implements the functionality described by the docstring and other details provided. Please ensure that the output format is Markdown, and only the generated code is included."
    generation_post_fix_with_cot = ("Please first analyze all of the input parameters of the focal method, for each parameter,"
                           " consider and then write down in details about what would be a valid input, what would be an invalid input, "
                           "then write down your thoughts on what are the edge cases that could potentially cause the method to fail. Make sure to include your thinking and analyzing steps as a separate docstring at the beginning of the test code. "
                           "After you finished thinking, please write some unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. "
                           "Please ensure that the output format is Markdown, and no explanations needed.")
    generation_post_fix_compile_failed_cot = (f"Please first analyze these errors, consider and then write down in details about what is causing the compile error and how should they be fixed. "
                f"Make sure to include your thinking and analyzing steps as a separate docstring at the beginning of the test code. "
                f"After you finished thinking, based on your analysis, rewrite the entire test suite to fix these errors "
                f"and make sure to include all necessary test cases. Please ensure that the output format is Markdown, and all java code is properly wrapped in java code blocks.")
    generation_post_fix_compile_failed = (
        f"Please first analyze these errors, consider in details about what is causing the compile error and how should they be fixed. "
        f"After you finished thinking, based on your analysis, rewrite the entire test suite to fix these errors "
        f"and make sure to include all necessary test cases. Please ensure that the output format is Markdown, and all java code is properly wrapped in java code blocks.")
    generation_post_fix_for_seq_score = "Please write a single unit test case in Java 11 and Junit 4 that you think is most likely to detect any bugs in the given code, you don't need to provide any of the import statements. Please ensure that the output format is Markdown, and no explanations are needed."

#     generation_post_fix_with_cot = """
# With the given information above, your task is to:
#
# 1. **Parameter Analysis with Detailed Reasoning**
#    - For each input parameter of the method, list:
#      - **Valid Inputs:** What constitutes a correct or acceptable input.
#      - **Invalid Inputs:** What inputs should be rejected or cause errors.
#      - **Edge Cases:** Any boundary or unusual inputs that might cause the method to behave unexpectedly or fail.
#    - **Important:** Provide your complete, unabridged internal chain-of-thought reasoning for this analysis. Include every detail of your thought process without omitting any steps.
#
# 2. **Unit Test Generation**
#    - Using your analysis, generate comprehensive unit tests in Java 11 with JUnit 4.
#    - Ensure the tests achieve maximum branch and line coverage for the focal method.
#
# 3. **Output Format**
#    - The entire output must be in Markdown java code block, which starts by ```java and end with ```.
#    - The analysis should be put in the very beginning of the output as a java docstring.
#    - Include both your full chain-of-thought reasoning and the final unit test code.
#    - Do not include any additional commentary beyond your detailed reasoning and the test code.
# """

    @staticmethod
    def generation_post_fix_with_min_test_num(min_test_num):
        return f"Please write at least {min_test_num} unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed."

    @staticmethod
    def generation_post_fix_with_min_test_num_compiled(min_test_num):
        return f"Please analyze these test, consider if they are correct and is capable for detecting bugs. After that, write at least {min_test_num} unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed."

    @staticmethod
    def generation_post_fix_with_min_test_num_compiled_cot(min_test_num):
        return f"Please analyze these test, for each test, consider then write down if the testing behavior matches the . After that, write at least {min_test_num} unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed."

    @staticmethod
    def generation_post_fix_with_min_test_num_compile_failed(min_test_num):
        return f"Please analyze these errors, then write at least {min_test_num} unit tests in Java 11 and Junit 4 that will fixes these errors and maximize both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed."

    @staticmethod
    def generation_post_fix_with_min_test_num_compile_failed_cot(min_test_num):
        return (f"Please first analyze these errors, consider and then write down in details about what is causing the compile error and how should they be fixed. "
                f"Make sure to include your thinking and analyzing steps as a separate docstring at the beginning of the test code. "
                f"After you finished thinking, based on your analysis, rewrite at least {min_test_num} unit tests in Java 11 and Junit 4 that will fixes these errors "
                f"and maximize both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed.")

    @staticmethod
    def generation_post_fix_with_min_test_num_and_cot(min_test_num):
        return (f"Please first analyze all of the input parameters of the focal method, for each parameter, "
                f"consider and then write down in details about what would be a valid input, what would be an invalid input, "
                f"then write down your thoughts on what are the edge cases that could potentially cause the method to fail. Make sure to include your thinking and analyzing steps as a separate docstring at the beginning of the test code. "
                f"After you finished thinking, please write at least {min_test_num} unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. "
                f"Please ensure that the output format is Markdown, and no explanations needed.")
#         return f"""
# With the given information above, your task is to:
#
# 1. **Parameter Analysis with Detailed Reasoning**
#    - For each input parameter of the method, list:
#      - **Valid Inputs:** What constitutes a correct or acceptable input.
#      - **Invalid Inputs:** What inputs should be rejected or cause errors.
#      - **Edge Cases:** Any boundary or unusual inputs that might cause the method to behave unexpectedly or fail.
#    - **Important:** Provide your complete, unabridged internal chain-of-thought reasoning for this analysis. Include every detail of your thought process without omitting any steps.
#
# 2. **Unit Test Generation**
#    - Using your analysis, generate at least {min_test_num} unit tests in Java 11 with JUnit 4.
#    - Ensure the tests achieve maximum branch and line coverage for the focal method.
#
# 3. **Output Format**
#    - The entire output must be in Markdown java code block, which starts by ```java and end with ```.
#    - The analysis should be put in the very beginning of the output as a java docstring.
#    - Include both your full chain-of-thought reasoning and the final unit test code.
#    - Do not include any additional commentary beyond your detailed reasoning and the test code.
# """


class Gemma():
    init_prompt = '<start_of_turn>user\n'
    generation_post_fix = 'Please write some unit tests in Java 11 and Junit 4 with maximizing both branch and line coverage. Please ensure that the output format is Markdown, and no explanations needed.<end_of_turn>\n<start_of_turn>model'


class CodeLlama_Chat(BasicModel):

    def apply_chat(self, conversations):
        prompt = ""
        for conversation in conversations:
            role = conversation['role']
            message = conversation['message']
            if role == 'system':
                # Your task is to write unit tests to check the correctness of a method.
                prompt += f"<s>[INST] <<SYS>>\n{message}\n<</SYS>>\n\n"
            if role == 'init_user':
                prompt += f"{message} [/INST] "
            if role == 'init_response':
                prompt += f"{message} </s>"
            if role == "user":
                prompt += f"<s>[INST] {message} [/INST] "
            if role == 'assistant':
                if message:
                    prompt += f" {message} </s>"
                else:
                    pass

        return prompt


class DeepSeek_Coder_Chat(BasicModel):

    def apply_chat(self, conversations):
        prompt = ""
        for conversation in conversations:
            role = conversation['role']
            message = conversation['message']
            if role == 'system':
                prompt += "You are an AI programming assistant, utilizing the DeepSeek Coder model, developed by DeepSeek Company, and you only answer questions related to computer science. For politically sensitive questions, security and privacy issues, and other non-computer science questions, you will refuse to answer.\n"
            if role in ["user", "init_user"]:
                prompt += f"### Instruction:\n {message} \n"
            if role in ['assistant', 'init_response']:
                if message:
                    prompt += f"### Response:\n {message} <|EOT|>\n"
                else:
                    prompt += f"### Response:"

        return prompt


class Phind_Chat(BasicModel):

    def apply_chat(self, conversations):
        prompt = ""
        for conversation in conversations:
            role = conversation['role']
            message = conversation['message']
            if role == 'system':
                prompt += "### System Prompt\nYou are an intelligent programming assistant.\n\n"
            if role in ["user", 'init_user']:
                prompt += f"### User Message:\n {message} \n\n"
            if role in ['assistant', 'init_response']:
                if message:
                    prompt += f"### Assistant:\n {message} \n\n"
                else:
                    prompt += f"### Assistant:"
        return prompt

#
