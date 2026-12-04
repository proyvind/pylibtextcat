#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <textcat.h>

static constexpr char capsule_name[] = "textcat.classifier";

static void release_classifier(PyObject *capsule)
{
    textcat_Done(PyCapsule_GetPointer(capsule, capsule_name));
}

static PyObject *open_classifier([[maybe_unused]] PyObject *module, PyObject *args)
{
    const char *config, *prefix;
    if (!PyArg_ParseTuple(args, "yy:open", &config, &prefix))
        return nullptr;
    auto handle = special_textcat_Init(config, prefix);
    if (!handle) {
        PyErr_SetString(PyExc_OSError, "Cannot load configuration or fingerprint files");
        return nullptr;
    }
    auto capsule = PyCapsule_New(handle, capsule_name, release_classifier);
    if (!capsule)
        textcat_Done(handle);
    return capsule;
}

static PyObject *classify([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule;
    const char *data;
    Py_ssize_t length, limit;
    if (!PyArg_ParseTuple(args, "Oy#n:classify", &capsule, &data, &length, &limit))
        return nullptr;
    auto handle = PyCapsule_GetPointer(capsule, capsule_name);
    if (!handle)
        return nullptr;
    if (limit < 0 || limit > length) {
        PyErr_SetString(PyExc_ValueError, "size outside buffer");
        return nullptr;
    }
    auto candidates = textcat_GetClassifyFullOutput(handle);
    if (!candidates)
        return PyErr_NoMemory();
    const int count = textcat_ClassifyFull(handle, data, (size_t)limit, candidates);
    PyObject *result = nullptr;
    if (count <= 0) {
        result = PyLong_FromLong(count);
    } else if ((result = PyList_New(count))) {
        for (int i = 0; i < count; ++i) {
            auto name = PyUnicode_FromString(candidates[i].name);
            if (!name) {
                Py_CLEAR(result);
                break;
            }
            PyList_SET_ITEM(result, i, name);
        }
    }
    textcat_ReleaseClassifyFullOutput(handle, candidates);
    return result;
}

static PyObject *languages([[maybe_unused]] PyObject *module, PyObject *capsule)
{
    auto handle = PyCapsule_GetPointer(capsule, capsule_name);
    if (!handle)
        return nullptr;
    auto count = textcat_GetLanguageCount(handle);
    auto result = PyList_New(count);
    if (!result)
        return nullptr;
    for (uint4 i = 0; i < count; ++i) {
        auto name = PyUnicode_FromString(textcat_GetLanguageName(handle, i));
        if (!name) {
            Py_DECREF(result);
            return nullptr;
        }
        PyList_SET_ITEM(result, i, name);
    }
    return result;
}

static PyMethodDef methods[] = {
    {"open", open_classifier, METH_VARARGS, "Load a fingerprint database."},
    {"classify", classify, METH_VARARGS, "Classify UTF-8 bytes."},
    {"languages", languages, METH_O, "List fingerprint names."},
    {}
};

static int initialize(PyObject *module)
{
    if (PyModule_AddIntConstant(module, "SHORT", TEXTCAT_RESULT_SHORT) < 0 ||
        PyModule_AddStringConstant(module, "version", textcat_Version()) < 0)
        return -1;
    return 0;
}

static PyModuleDef_Slot slots[] = {{Py_mod_exec, initialize}, {}};
static struct PyModuleDef definition = {
    PyModuleDef_HEAD_INIT,
    .m_name = "_textcat",
    .m_methods = methods,
    .m_slots = slots,
};

PyMODINIT_FUNC PyInit__textcat(void)
{
    return PyModuleDef_Init(&definition);
}
