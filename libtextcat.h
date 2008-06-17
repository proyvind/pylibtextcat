#ifndef LIBTEXTCAT_H
#define LIBTEXTCAT_H 1

#include <Python.h>
#include <structmember.h>

typedef struct
{
        PyObject_HEAD
        void *handle;
} libTextCatObject;

PyObject *shortException, *unknownException;

#endif /* LIBTEXTCAT_H */
