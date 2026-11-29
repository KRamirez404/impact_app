import 'dart:convert';
import 'package:get_storage/get_storage.dart';
import '../../../../core/constants/storage_keys.dart';
import '../../domain/entities/user_entity.dart';
import '../../domain/entities/city_entity.dart';
import '../../domain/repositories/auth_repository.dart';
import '../datasources/auth_remote_datasource.dart';

class AuthRepositoryImpl implements AuthRepository {
  final AuthRemoteDataSource dataSource;
  final GetStorage storage;

  AuthRepositoryImpl({required this.dataSource, required this.storage});

  @override
  Future<String> login(String correo, String contrasena) async {
    final (token, user) = await dataSource.login(correo, contrasena);
    await storage.write(StorageKeys.token, token);
    await storage.write(StorageKeys.user, jsonEncode(user.toJson()));
    return token;
  }

  @override
  Future<void> requestPasswordReset(String correo) =>
      dataSource.requestPasswordReset(correo);

  @override
  Future<UserEntity> register({
    required String nombre,
    required String apellido,
    required String correo,
    required String contrasena,
    String? telefono,
    String? rol,
    bool aceptaTratamiento = false,
  }) async {
    return dataSource.register(
      nombre: nombre,
      apellido: apellido,
      correo: correo,
      contrasena: contrasena,
      telefono: telefono,
      rol: rol,
      aceptaTratamiento: aceptaTratamiento,
    );
  }

  @override
  Future<void> deleteAccount() async {
    await dataSource.deleteAccount();
    await storage.remove(StorageKeys.token);
    await storage.remove(StorageKeys.user);
  }

  @override
  Future<UserEntity> me() async {
    final user = await dataSource.me();
    await storage.write(StorageKeys.user, jsonEncode(user.toJson()));
    return user;
  }

  @override
  Future<List<CityEntity>> getCities() => dataSource.getCities();

  @override
  Future<UserEntity> updatePreferences({required bool mostrarFotoTop}) async {
    final user = await dataSource.updatePreferences(
      mostrarFotoTop: mostrarFotoTop,
    );
    await storage.write(StorageKeys.user, jsonEncode(user.toJson()));
    return user;
  }

  @override
  Future<UserEntity> changeRole(String rol) async {
    final user = await dataSource.changeRole(rol);
    await storage.write(StorageKeys.user, jsonEncode(user.toJson()));
    return user;
  }

  @override
  Future<UserEntity> updateProfile({
    required String nombre,
    required String apellido,
    required String correo,
    String? telefono,
    String? biografia,
    String? fotoPerfil,
    int? idCiudad,
  }) async {
    final user = await dataSource.updateProfile(
      nombre: nombre,
      apellido: apellido,
      correo: correo,
      telefono: telefono,
      biografia: biografia,
      fotoPerfil: fotoPerfil,
      idCiudad: idCiudad,
    );
    await storage.write(StorageKeys.user, jsonEncode(user.toJson()));
    return user;
  }
}
