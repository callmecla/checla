// GENERATED FILE — do not edit.
//
// All build-time (cookiecutter / jinja) declarations live here so that
// `main.dart` stays plain, editable Dart with no template noise.

import 'dart:convert';

import 'package:flet/flet.dart';


import 'package:flet_camera/flet_camera.dart' as flet_camera;

import 'package:flet_permission_handler/flet_permission_handler.dart' as flet_permission_handler;







const pythonModuleName = "main";

final hideWindowOnStart =
    bool.tryParse("None".toLowerCase()) ?? false;

const bootScreenName = "flet";

final bootScreenOptions = (jsonDecode(utf8
        .decode(base64Decode("e30=")))
    as Map)
    .cast<String, dynamic>();

List<FletExtension> extensions = [

  flet_camera.Extension(),

  flet_permission_handler.Extension(),

];
