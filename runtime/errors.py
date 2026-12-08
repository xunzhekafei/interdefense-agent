"""运行时通用错误。"""


class WorkflowInputError(Exception):
    """workflow 参数/输入有问题，属于可预期的用户错误。"""
