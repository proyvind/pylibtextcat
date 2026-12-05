#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#ifdef HAVE_UNISTD_H
#include <unistd.h>
#endif
#include <constants.h>
#include <fingerprint.h>
#include <textcat.h>

#ifndef PYLIBTEXTCAT_DATADIR
#define PYLIBTEXTCAT_DATADIR ""
#endif

#if defined(_POSIX_VERSION) && _POSIX_VERSION >= 200809L
#define TEXTCAT_HAVE_FMEMOPEN 1
#endif

static constexpr char capsule_name[] = "textcat.classifier";

typedef struct {
    void *db;
    PyThread_type_lock lock;
    int min_document_size;
    int utf8_aware;
    uint4 profile_count;
    bool lib_349;
} Classifier;

static void destroy_classifier(Classifier *classifier)
{
    textcat_Done(classifier->db);
    if (classifier->lock)
        PyThread_free_lock(classifier->lock);
    PyMem_Free(classifier);
}

static void release_classifier(PyObject *capsule)
{
    destroy_classifier(PyCapsule_GetPointer(capsule, capsule_name));
}

static PyObject *open_classifier([[maybe_unused]] PyObject *module, PyObject *args)
{
    const char *config, *prefix;
    if (!PyArg_ParseTuple(args, "yy:open", &config, &prefix))
        return nullptr;

    void *db;
    Py_BEGIN_ALLOW_THREADS
    db = special_textcat_Init(config, prefix);
    Py_END_ALLOW_THREADS
    if (!db) {
        PyErr_Format(PyExc_OSError, "Cannot load configuration %R or its fingerprints",
                     PyTuple_GET_ITEM(args, 0));
        return nullptr;
    }
    Classifier *classifier = PyMem_Malloc(sizeof(*classifier));
    if (!classifier) {
        textcat_Done(db);
        return PyErr_NoMemory();
    }
    classifier->db = db;
    classifier->min_document_size = MINDOCSIZE;
    classifier->utf8_aware = TC_TRUE;
    classifier->profile_count = textcat_GetLanguageCount(db);
    classifier->lib_349 = strcmp(textcat_Version(), "3.4.9") == 0;
    classifier->lock = PyThread_allocate_lock();
    if (!classifier->lock) {
        destroy_classifier(classifier);
        return PyErr_NoMemory();
    }
    auto capsule = PyCapsule_New(classifier, capsule_name, release_classifier);
    if (!capsule)
        destroy_classifier(classifier);
    return capsule;
}

static PyObject *languages([[maybe_unused]] PyObject *module, PyObject *capsule)
{
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    auto count = textcat_GetLanguageCount(classifier->db);
    // The database owns its immutable names for the lifetime of the capsule.
    auto result = PyList_New(count);
    if (!result)
        return nullptr;
    for (uint4 i = 0; i < count; ++i) {
        auto name = PyUnicode_FromString(textcat_GetLanguageName(classifier->db, i));
        if (!name) {
            Py_DECREF(result);
            return nullptr;
        }
        PyList_SET_ITEM(result, i, name);
    }
    return result;
}

static PyObject *enabled_mask([[maybe_unused]] PyObject *module, PyObject *capsule)
{
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    auto count = textcat_GetLanguageCount(classifier->db);
    auto result = PyBytes_FromStringAndSize(nullptr, count);
    if (!result)
        return nullptr;
    char *mask = PyBytes_AS_STRING(result);
    Py_BEGIN_ALLOW_THREADS
    PyThread_acquire_lock(classifier->lock, WAIT_LOCK);
    for (uint4 i = 0; i < count; ++i)
        mask[i] = (char)textcat_IsLanguageEnabled(classifier->db, i);
    PyThread_release_lock(classifier->lock);
    Py_END_ALLOW_THREADS
    return result;
}

static PyObject *set_enabled_mask([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule, *selection;
    if (!PyArg_ParseTuple(args, "OS:set_enabled_mask", &capsule, &selection))
        return nullptr;
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    auto count = textcat_GetLanguageCount(classifier->db);
    const char *mask = PyBytes_AS_STRING(selection);
    if (PyBytes_GET_SIZE(selection) != (Py_ssize_t)count) {
        PyErr_SetString(PyExc_ValueError, "Expected one flag per fingerprint");
        return nullptr;
    }
    for (uint4 i = 0; i < count; ++i) {
        if (mask[i] != TC_TRUE && mask[i] != TC_FALSE) {
            PyErr_SetString(PyExc_ValueError, "Language flags must be zero or one");
            return nullptr;
        }
    }
    // All indices and flags are valid before the first native write.
    Py_BEGIN_ALLOW_THREADS
    PyThread_acquire_lock(classifier->lock, WAIT_LOCK);
    for (uint4 i = 0; i < count; ++i)
        textcat_SetLanguageEnabled(classifier->db, i, mask[i]);
    PyThread_release_lock(classifier->lock);
    Py_END_ALLOW_THREADS
    Py_RETURN_NONE;
}

// libexttextcat supplies setters only. Publish each value under the same lock
// as classification, after the native setter succeeds.
static int classifier_property(Classifier *classifier, textcat_Property property,
                               int *current, bool update, int value)
{
    int status = 0;
    Py_BEGIN_ALLOW_THREADS
    PyThread_acquire_lock(classifier->lock, WAIT_LOCK);
    if (update) {
        status = textcat_SetProperty(classifier->db, property, value);
        if (status == 0)
            *current = value;
    }
    value = *current;
    PyThread_release_lock(classifier->lock);
    Py_END_ALLOW_THREADS
    if (status != 0) {
        PyErr_SetString(PyExc_ValueError, "libexttextcat rejected the classifier setting");
        return -1;
    }
    return value;
}

static PyObject *minimum_size([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule;
    int value = 0;
    if (!PyArg_ParseTuple(args, "O|i:minimum_size", &capsule, &value))
        return nullptr;
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    bool update = PyTuple_GET_SIZE(args) == 2;
    if (update && value < 1) {
        PyErr_SetString(PyExc_ValueError, "min_document_size must be positive");
        return nullptr;
    }
    value = classifier_property(classifier, TCPROP_MINIMUM_DOCUMENT_SIZE,
                                &classifier->min_document_size, update, value);
    return value < 0 ? nullptr : PyLong_FromLong(value);
}

static PyObject *utf8_aware([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule, *enabled = nullptr;
    if (!PyArg_ParseTuple(args, "O|O!:utf8_aware", &capsule, &PyBool_Type, &enabled))
        return nullptr;
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    int value = classifier_property(classifier, TCPROP_UTF8AWARE, &classifier->utf8_aware,
                                    enabled != nullptr, enabled == Py_True);
    return value < 0 ? nullptr : PyBool_FromLong(value);
}

static const char *document_bytes(PyObject *document, Py_ssize_t *length, Py_ssize_t index)
{
    if (PyUnicode_Check(document))
        return PyUnicode_AsUTF8AndSize(document, length);
    if (PyBytes_Check(document)) {
        *length = PyBytes_GET_SIZE(document);
        return PyBytes_AS_STRING(document);
    }
    if (index < 0)
        PyErr_SetString(PyExc_TypeError, "buffer must be str or bytes");
    else
        PyErr_Format(PyExc_TypeError, "buffers[%zd] must be str or bytes", index);
    return nullptr;
}

static bool valid_text(const char *data, Py_ssize_t length, Py_ssize_t index)
{
    if (!memchr(data, '\0', (size_t)length))
        return true;
    if (index < 0)
        PyErr_SetString(PyExc_ValueError, "text contains an embedded NUL");
    else
        PyErr_Format(PyExc_ValueError, "buffers[%zd] contains an embedded NUL", index);
    return false;
}

// fp_Print writes ranked n-grams to a FILE. The longest possible profile
// fits in a fixed buffer, including a newline per entry and a trailing NUL.
static int render_fingerprint(void *model, char *output, size_t capacity, long *length)
{
#ifdef TEXTCAT_HAVE_FMEMOPEN
    FILE *stream = fmemopen(output, capacity, "w");
#else
    FILE *stream = tmpfile();
#endif
    if (!stream)
        return errno ? errno : EIO;

    int error = 0;
    errno = 0;
    fp_Print(model, stream);
    *length = ftell(stream);
    if (*length <= 0 || ferror(stream) || fflush(stream) == EOF)
        error = errno ? errno : EIO;
    else if ((size_t)*length >= capacity)
        error = EOVERFLOW;
#ifndef TEXTCAT_HAVE_FMEMOPEN
    else if (fseek(stream, 0, SEEK_SET) ||
             fread(output, 1, (size_t)*length, stream) != (size_t)*length)
        error = errno ? errno : EIO;
#endif
    if (fclose(stream) != 0 && !error)
        error = errno ? errno : EIO;
    return error;
}

static PyObject *create_fingerprint([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *document, *utf8;
    int max_ngrams, minimum;
    if (!PyArg_ParseTuple(args, "OiiO!:create_fingerprint", &document, &max_ngrams,
                          &minimum, &PyBool_Type, &utf8))
        return nullptr;
    if (max_ngrams < 1 || max_ngrams > MAXNGRAMS) {
        PyErr_Format(PyExc_ValueError, "max_ngrams must be between 1 and %d", MAXNGRAMS);
        return nullptr;
    }
    if (minimum < 1) {
        PyErr_SetString(PyExc_ValueError, "min_document_size must be positive");
        return nullptr;
    }
    Py_ssize_t length;
    const char *data = document_bytes(document, &length, -1);
    if (!data || !valid_text(data, length, -1))
        return nullptr;
    if (length < minimum)
        return PyLong_FromLong(TEXTCAT_RESULT_SHORT);
    void *model = fp_Init(nullptr);
    if (!model)
        return PyErr_NoMemory();

    char output[MAXNGRAMS * (MAXNGRAMSIZE + 1) + 1];
    long written = 0;
    int created, error;
    int utf8_mode = utf8 == Py_True ? TC_TRUE : TC_FALSE;
    Py_BEGIN_ALLOW_THREADS
    fp_SetProperty(model, TCPROP_UTF8AWARE, utf8_mode);
    fp_SetProperty(model, TCPROP_MINIMUM_DOCUMENT_SIZE, minimum);
    errno = 0;
    created = fp_Create(model, data, (size_t)length, (uint4)max_ngrams);
    if (created)
        error = render_fingerprint(model, output, sizeof(output), &written);
    else
        error = errno == ENOMEM ? ENOMEM : 0;
    fp_Done(model);
    Py_END_ALLOW_THREADS
    if (error == ENOMEM)
        return PyErr_NoMemory();
    if (error) {
        errno = error;
        return PyErr_SetFromErrno(PyExc_OSError);
    }
    if (!created)
        return PyLong_FromLong(TEXTCAT_RESULT_SHORT);
    return PyBytes_FromStringAndSize(output, written);
}

// Stock 3.4.9 fills the caller's entire score array before applying its cutoff.
// A rounded cutoff equal to the minimum rejects every candidate and leaves
// that array in database order. Other library versions use their own verdict.
static int recover_349_minimum(candidate_t *scores, uint4 size)
{
    int best = MAXSCORE;
    for (uint4 i = 0; i < size; ++i)
        if (scores[i].score < best)
            best = scores[i].score;
    if (best == MAXSCORE || (int)(best * THRESHOLDVALUE) != best)
        return TEXTCAT_RESULT_UNKNOWN;
    int matches = 0;
    for (uint4 i = 0; i < size; ++i) {
        if (scores[i].score != best)
            continue;
        if (matches == MAXCANDIDATES)
            return TEXTCAT_RESULT_UNKNOWN;
        scores[matches++] = scores[i];
    }
    return matches;
}

static int classify_document(Classifier *classifier, const char *data, Py_ssize_t length,
                             candidate_t *candidates)
{
    int count;
    // A call owns its candidate buffer. The database is shared with the setters.
    Py_BEGIN_ALLOW_THREADS
    PyThread_acquire_lock(classifier->lock, WAIT_LOCK);
    bool check_scores = classifier->lib_349 && classifier->profile_count != 0;
    if (check_scores)
        candidates[0].name = nullptr;  // 3.4.9 can return UNKNOWN before writing any score.
    count = textcat_ClassifyFull(classifier->db, data, (size_t)length, candidates);
    if (count == TEXTCAT_RESULT_UNKNOWN && check_scores && candidates[0].name)
        count = recover_349_minimum(candidates, classifier->profile_count);
    PyThread_release_lock(classifier->lock);
    Py_END_ALLOW_THREADS
    return count;
}

static PyObject *matches(const candidate_t *candidates, int count, bool ranked)
{
    auto result = PyList_New(count);
    if (!result)
        return nullptr;
    for (int i = 0; i < count; ++i) {
        const candidate_t *match = &candidates[i];
        auto item = ranked ? Py_BuildValue("(si)", match->name, match->score)
                           : PyUnicode_FromString(match->name);
        if (!item) {
            Py_DECREF(result);
            return nullptr;
        }
        PyList_SET_ITEM(result, i, item);
    }
    return result;
}

static PyObject *classify([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule, *document, *size;
    int ranked = 0;
    if (!PyArg_ParseTuple(args, "OOO|p:classify", &capsule, &document, &size, &ranked))
        return nullptr;
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    Py_ssize_t length;
    const char *data = document_bytes(document, &length, -1);
    if (!data)
        return nullptr;
    auto limit = PyNumber_AsSsize_t(size, nullptr);
    if (limit == -1 && PyErr_Occurred())
        return nullptr;
    if (limit < 0) {
        PyErr_SetString(PyExc_ValueError, "size outside buffer");
        return nullptr;
    }
    if (limit > length) {
        if (PyErr_WarnEx(PyExc_UserWarning, "size exceeds the buffer, processing the full buffer", 2) < 0)
            return nullptr;
        limit = length;
    }
    Py_ssize_t used = limit ? limit : length;
    if (!valid_text(data, used, -1))
        return nullptr;
    auto candidates = textcat_GetClassifyFullOutput(classifier->db);
    if (!candidates)
        return PyErr_NoMemory();
    int count = classify_document(classifier, data, used, candidates);
    auto result = count > 0 ? matches(candidates, count, ranked) : PyLong_FromLong(count);
    textcat_ReleaseClassifyFullOutput(classifier->db, candidates);
    return result;
}

static PyObject *classify_many([[maybe_unused]] PyObject *module, PyObject *args)
{
    PyObject *capsule, *buffers, *failure;
    int ranked;
    if (!PyArg_ParseTuple(args, "OOpO:classify_many", &capsule, &buffers, &ranked, &failure))
        return nullptr;
    Classifier *classifier = PyCapsule_GetPointer(capsule, capsule_name);
    if (!classifier)
        return nullptr;
    if (PyUnicode_Check(buffers) || PyBytes_Check(buffers)) {
        PyErr_SetString(PyExc_TypeError, "buffers must be an iterable of documents");
        return nullptr;
    }
    auto iterator = PyObject_GetIter(buffers);
    if (!iterator)
        return nullptr;
    auto candidates = textcat_GetClassifyFullOutput(classifier->db);
    if (!candidates) {
        Py_DECREF(iterator);
        return PyErr_NoMemory();
    }
    auto results = PyList_New(0);
    PyObject *document;
    while (results && (document = PyIter_Next(iterator))) {
        auto index = PyList_GET_SIZE(results);
        Py_ssize_t length;
        const char *data = document_bytes(document, &length, index);
        PyObject *item = nullptr;
        if (data && valid_text(data, length, index) && PyErr_CheckSignals() == 0) {
            int count = classify_document(classifier, data, length, candidates);
            item = count > 0 ? matches(candidates, count, ranked)
                             : PyObject_CallFunction(failure, "in", count, index);
        }
        Py_DECREF(document);
        if (!item)
            break;
        int status = PyList_Append(results, item);
        Py_DECREF(item);
        if (status < 0)
            break;
    }
    if (PyErr_Occurred())
        Py_CLEAR(results);
    textcat_ReleaseClassifyFullOutput(classifier->db, candidates);
    Py_DECREF(iterator);
    return results;
}

static PyMethodDef methods[] = {
    {"open", open_classifier, METH_VARARGS, "Load a fingerprint database."},
    {"languages", languages, METH_O, "List fingerprint names."},
    {"enabled_mask", enabled_mask, METH_O, "Read the active fingerprint flags."},
    {"set_enabled_mask", set_enabled_mask, METH_VARARGS, "Replace the active fingerprint flags."},
    {"minimum_size", minimum_size, METH_VARARGS, "Read or set the minimum document size."},
    {"utf8_aware", utf8_aware, METH_VARARGS, "Read or set UTF-8-aware n-gram counting."},
    {"create_fingerprint", create_fingerprint, METH_VARARGS, "Train and serialize a language profile."},
    {"classify", classify, METH_VARARGS, "Classify a single document."},
    {"classify_many", classify_many, METH_VARARGS, "Classify an iterable using one candidate buffer."},
    {}
};

static int initialize(PyObject *module)
{
    auto datadir = PyUnicode_DecodeFSDefault(PYLIBTEXTCAT_DATADIR);
    if (!datadir)
        return -1;
    int added = PyModule_AddObjectRef(module, "system_data", datadir);
    Py_DECREF(datadir);
    if (added < 0)
        return -1;
    if (PyModule_AddIntConstant(module, "SHORT", TEXTCAT_RESULT_SHORT) < 0 ||
        PyModule_AddIntConstant(module, "MAX_NGRAMS", MAXNGRAMS) < 0 ||
        PyModule_AddIntConstant(module, "MIN_DOCUMENT_SIZE", MINDOCSIZE) < 0 ||
        PyModule_AddStringConstant(module, "version", textcat_Version()) < 0)
        return -1;
    return 0;
}

static PyModuleDef_Slot slots[] = {
    {Py_mod_exec, initialize},
#if PY_VERSION_HEX >= 0x030d0000
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
#endif
    {}
};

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
