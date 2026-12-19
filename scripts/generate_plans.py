"""Regenerate the five JMX files using only the Python standard library."""
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
# scenario: users, ramp-up seconds, loops, duration seconds (None = fixed loops)
SCENARIOS = {
    "baseline": (1, 1, 1, None),
    "load": (50, 30, 5, None),
    "stress": (200, 120, -1, 180),
    "spike": (100, 1, 3, None),
    "endurance": (20, 10, -1, 1800),
}

def prop(parent, name, value, kind="stringProp"):
    child = ET.SubElement(parent, kind, name=name)
    child.text = str(value).lower() if isinstance(value, bool) else str(value)
    return child

def property_value(name, default):
    return "${__P(" + name + "," + str(default) + ")}"

def element(parent, cls, gui, label):
    node = ET.SubElement(parent, cls, guiclass=gui, testclass=cls, testname=label, enabled="true")
    tree = ET.SubElement(parent, "hashTree")
    return node, tree

def empty_args(node, name="HTTPsampler.Arguments"):
    args = ET.SubElement(node, "elementProp", name=name, elementType="Arguments")
    return ET.SubElement(args, "collectionProp", name="Arguments.arguments")

def csv_config(tree, filename, variables, property_name):
    node, _ = element(tree, "CSVDataSet", "TestBeanGUI", filename)
    for key, value in {
        "filename": property_value(property_name, "../test-data/" + filename),
        "fileEncoding": "UTF-8", "variableNames": variables, "delimiter": ",",
        "shareMode": "shareMode.all",
    }.items():
        prop(node, key, value)
    for key, val in {"ignoreFirstLine": True, "quotedData": False, "recycle": True, "stopThread": False}.items():
        prop(node, key, val, "boolProp")

def headers(tree, label, values):
    node, _ = element(tree, "HeaderManager", "HeaderPanel", label)
    entries = ET.SubElement(node, "collectionProp", name="HeaderManager.headers")
    for name, value in values.items():
        row = ET.SubElement(entries, "elementProp", name="", elementType="Header")
        prop(row, "Header.name", name)
        prop(row, "Header.value", value)

def assertion(tree, label, field, pattern, mode):
    node, _ = element(tree, "ResponseAssertion", "AssertionGui", label)
    strings = ET.SubElement(node, "collectionProp", name="Asserion.test_strings")
    prop(strings, "0", pattern)
    prop(node, "Assertion.test_field", field)
    prop(node, "Assertion.assume_success", False, "boolProp")
    prop(node, "Assertion.test_type", mode, "intProp")

def sampler(tree, name, method, path, status, pattern, body=None, query=None, extract=False):
    node, sub = element(tree, "HTTPSamplerProxy", "HttpTestSampleGui", name)
    args = empty_args(node)
    if body is not None:
        arg = ET.SubElement(args, "elementProp", name="", elementType="HTTPArgument")
        prop(arg, "HTTPArgument.always_encode", False, "boolProp")
        prop(arg, "Argument.value", body)
        prop(arg, "Argument.metadata", "=")
        prop(node, "HTTPSampler.postBodyRaw", True, "boolProp")
    if query:
        arg = ET.SubElement(args, "elementProp", name="q", elementType="HTTPArgument")
        prop(arg, "HTTPArgument.always_encode", True, "boolProp")
        prop(arg, "Argument.name", "q")
        prop(arg, "Argument.value", query)
        prop(arg, "Argument.metadata", "=")
        prop(arg, "HTTPArgument.use_equals", True, "boolProp")
    prop(node, "HTTPSampler.path", path)
    prop(node, "HTTPSampler.method", method)
    prop(node, "HTTPSampler.follow_redirects", False, "boolProp")
    prop(node, "HTTPSampler.use_keepalive", True, "boolProp")
    if extract:
        node, _ = element(sub, "JSONPostProcessor", "JSONPostProcessorGui", "Extract auth token")
        prop(node, "JSONPostProcessor.referenceNames", "auth_token")
        prop(node, "JSONPostProcessor.jsonPathExprs", "$.token")
        prop(node, "JSONPostProcessor.match_numbers", "1")
        prop(node, "JSONPostProcessor.defaultValues", "MISSING_TOKEN")
    assertion(sub, "HTTP status " + str(status), "Assertion.response_code", str(status), 8)
    assertion(sub, "Validate JSON business response", "Assertion.response_data", pattern, 2)

def generate(scenario, users, rampup, loops, duration):
    root = ET.Element("jmeterTestPlan", version="1.2", properties="5.0", jmeter="5.6.3")
    main = ET.SubElement(root, "hashTree")
    plan, tree = element(main, "TestPlan", "TestPlanGui", "PerfPipeline - " + scenario)
    prop(plan, "TestPlan.comments", "Local demo store: login, browse, search, cart, order, logout")
    prop(plan, "TestPlan.functional_mode", False, "boolProp")
    prop(plan, "TestPlan.serialize_threadgroups", False, "boolProp")
    empty_args(plan, "TestPlan.user_defined_variables")
    group, children = element(tree, "ThreadGroup", "ThreadGroupGui", scenario.title() + " users")
    prop(group, "ThreadGroup.on_sample_error", "stopthread")
    loop = ET.SubElement(group, "elementProp", name="ThreadGroup.main_controller", elementType="LoopController", guiclass="LoopControlPanel", testclass="LoopController", testname="Loop Controller")
    prop(loop, "LoopController.continue_forever", False, "boolProp")
    prop(loop, "LoopController.loops", property_value("loops", loops))
    prop(group, "ThreadGroup.num_threads", property_value("users", users))
    prop(group, "ThreadGroup.ramp_time", property_value("rampup", rampup))
    prop(group, "ThreadGroup.scheduler", duration is not None, "boolProp")
    prop(group, "ThreadGroup.duration", property_value("duration", duration or 300))
    prop(group, "ThreadGroup.delay", "0")
    prop(group, "ThreadGroup.same_user_on_next_iteration", True, "boolProp")

    defaults, _ = element(children, "ConfigTestElement", "HttpDefaultsGui", "HTTP Request Defaults")
    empty_args(defaults)
    for key, value in {
        "domain": property_value("host", "localhost"), "port": property_value("port", 5000),
        "protocol": "http", "connect_timeout": "5000", "response_timeout": "15000",
        "implementation": "HttpClient4",
    }.items():
        prop(defaults, "HTTPSampler." + key, value)
    csv_config(children, "users.csv", "username,password", "users_csv")
    csv_config(children, "products.csv", "product_id,product_name,product_price,search_query", "products_csv")
    headers(children, "JSON content headers", {"Accept": "application/json", "Content-Type": "application/json"})
    timer, _ = element(children, "ConstantTimer", "ConstantTimerGui", "Think time (ms)")
    prop(timer, "ConstantTimer.delay", property_value("think_ms", 100))

    txn, journey = element(children, "TransactionController", "TransactionControllerGui", "TXN::Shopping journey")
    # Separate transaction sample; validator counts API samples only.
    prop(txn, "TransactionController.parent", False, "boolProp")
    prop(txn, "TransactionController.includeTimers", False, "boolProp")
    sampler(journey, "API::Login", "POST", "/api/login", 200, r'"token"\s*:\s*"[0-9a-f]{64}"',
            body='{"username":"${username}","password":"${password}"}', extract=True)
    _, authenticated = element(journey, "GenericController", "LogicControllerGui", "Authenticated requests")
    headers(authenticated, "Bearer token (correlated)", {"Authorization": "Bearer ${auth_token}"})
    sampler(authenticated, "API::Products", "GET", "/api/products", 200, r'"products"\s*:\s*\[\s*\{')
    sampler(authenticated, "API::Search", "GET", "/api/search", 200, r'"id"\s*:\s*"${product_id}"', query="${search_query}")
    sampler(authenticated, "API::Cart", "POST", "/api/cart", 200, r'"status"\s*:\s*"added"',
            body='{"product_id":"${product_id}","quantity":1}')
    sampler(authenticated, "API::Order", "POST", "/api/order", 201, r'"status"\s*:\s*"placed"')
    sampler(authenticated, "API::Logout", "POST", "/api/logout", 200, r'"status"\s*:\s*"logged_out"')
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(ROOT / "jmeter" / (scenario + "-test.jmx"), encoding="UTF-8", xml_declaration=True)

if __name__ == "__main__":
    for scenario, values in SCENARIOS.items():
        generate(scenario, *values)
