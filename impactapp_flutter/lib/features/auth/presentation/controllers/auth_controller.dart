import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:get/get.dart';
import 'package:get_storage/get_storage.dart';
import '../../../../app/routes/app_routes.dart';
import '../../../../core/constants/storage_keys.dart';
import '../../../../core/error/error_mapper.dart';
import '../../domain/entities/user_entity.dart';
import '../../domain/usecases/login_usecase.dart';
import '../../domain/usecases/register_usecase.dart';
import '../../domain/usecases/update_profile_usecase.dart';
import '../../domain/usecases/get_profile_cities_usecase.dart';
import '../../domain/entities/city_entity.dart';
import '../../domain/repositories/auth_repository.dart';
import '../../infrastructure/models/user_model.dart';

class AuthController extends GetxController {
  AuthController({
    required this.loginUseCase,
    required this.registerUseCase,
    required this.updateProfileUseCase,
    required this.getProfileCitiesUseCase,
    required this.repository,
    required this.storage,
  });

  final LoginUseCase loginUseCase;
  final RegisterUseCase registerUseCase;
  final UpdateProfileUseCase updateProfileUseCase;
  final GetProfileCitiesUseCase getProfileCitiesUseCase;
  final AuthRepository repository;
  final GetStorage storage;

  final isLoading = false.obs;
  final isUpdatingProfile = false.obs;
  final user = Rxn<UserEntity>();

  @override
  void onInit() {
    super.onInit();
    loadUserFromStorage();
  }

  @override
  void onClose() {
    super.onClose();
  }

  void showSuccess(String msg) {
    Get.snackbar(
      'Éxito',
      msg,
      backgroundColor: Colors.green,
      colorText: Colors.white,
    );
  }

  void showError(String msg) {
    Get.snackbar(
      'Error',
      msg,
      backgroundColor: Colors.red,
      colorText: Colors.white,
    );
  }

  Future<void> loadUserFromStorage() async {
    final cached = storage.read<String>(StorageKeys.user);
    if (cached != null) {
      user.value = UserModel.fromJson(
        jsonDecode(cached) as Map<String, dynamic>,
      );
    }
  }

  Future<void> checkSession() async {
    final token = storage.read<String>(StorageKeys.token);
    if (token == null || token.isEmpty) {
      Get.offAllNamed(AppRoutes.login);
      return;
    }
    try {
      isLoading.value = true;
      user.value = await repository.me();
      final nextRoute = user.value?.rol == 'soporte'
          ? AppRoutes.supportHome
          : AppRoutes.home;
      Get.offAllNamed(nextRoute);
    } catch (_) {
      logout();
    } finally {
      isLoading.value = false;
    }
  }

  Future<void> login(String correo, String contrasena) async {
    try {
      isLoading.value = true;
      await loginUseCase(correo, contrasena);
      await loadUserFromStorage();
      try {
        user.value = await repository.me();
      } catch (_) {
        // Si falla me(), usamos los datos guardados del login
      }
      final nextRoute = user.value?.rol == 'soporte'
          ? AppRoutes.supportHome
          : AppRoutes.home;
      await Get.offAllNamed(nextRoute);
      showSuccess('Bienvenido a ImpactApp');
    } catch (e) {
      showError(friendlyError(e));
    } finally {
      isLoading.value = false;
    }
  }

  Future<void> requestPasswordReset(String correo) async {
    try {
      isLoading.value = true;
      await repository.requestPasswordReset(correo);
      showSuccess(
        'Si el correo está registrado, recibirás un enlace para restablecer tu contraseña.',
      );
    } catch (e) {
      showError(friendlyError(e));
    } finally {
      isLoading.value = false;
    }
  }

  Future<void> register({
    required String nombre,
    required String apellido,
    required String correo,
    required String contrasena,
    String? telefono,
    String? rol,
    bool aceptaTratamiento = false,
  }) async {
    try {
      isLoading.value = true;
      await registerUseCase(
        nombre: nombre,
        apellido: apellido,
        correo: correo,
        contrasena: contrasena,
        telefono: telefono,
        rol: rol,
        aceptaTratamiento: aceptaTratamiento,
      );
      showSuccess('Registro exitoso');
      Get.offAllNamed(AppRoutes.login);
    } catch (e) {
      showError(friendlyError(e));
    } finally {
      isLoading.value = false;
    }
  }

  Future<bool> deleteAccount() async {
    try {
      await repository.deleteAccount();
      user.value = null;
      Get.offAllNamed(AppRoutes.login);
      Get.snackbar(
        'Cuenta eliminada',
        'Tus datos personales fueron suprimidos de la plataforma.',
        backgroundColor: Colors.red,
        colorText: Colors.white,
      );
      return true;
    } catch (e) {
      showError(friendlyError(e));
      return false;
    }
  }

  Future<void> logout() async {
    await storage.remove(StorageKeys.token);
    await storage.remove(StorageKeys.user);
    await storage.remove(StorageKeys.pendingWompiPayment);
    user.value = null;
    Get.offAllNamed(AppRoutes.login);
  }

  Future<List<CityEntity>> getProfileCities() => getProfileCitiesUseCase();

  Future<bool> setMostrarFotoTop(bool value) async {
    try {
      isUpdatingProfile.value = true;
      user.value = await repository.updatePreferences(mostrarFotoTop: value);
      return true;
    } catch (e) {
      showError(friendlyError(e));
      return false;
    } finally {
      isUpdatingProfile.value = false;
    }
  }

  Future<bool> changeRole(String rol) async {
    try {
      isUpdatingProfile.value = true;
      user.value = await repository.changeRole(rol);
      return true;
    } catch (e) {
      showError(friendlyError(e));
      return false;
    } finally {
      isUpdatingProfile.value = false;
    }
  }

  Future<bool> updateProfile({
    required String nombre,
    required String apellido,
    required String correo,
    String? telefono,
    String? biografia,
    String? fotoPerfil,
    int? idCiudad,
  }) async {
    try {
      isUpdatingProfile.value = true;
      final updatedUser = await updateProfileUseCase(
        nombre: nombre,
        apellido: apellido,
        correo: correo,
        telefono: telefono,
        biografia: biografia,
        fotoPerfil: fotoPerfil,
        idCiudad: idCiudad,
      );
      user.value = updatedUser;
      return true;
    } catch (e) {
      showError(friendlyError(e));
      return false;
    } finally {
      isUpdatingProfile.value = false;
    }
  }
}
