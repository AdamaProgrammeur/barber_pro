"""Client HTTP minimal pour la facturation et SoftPay PayDunya."""
import os

import requests


class PayDunyaError(Exception):
    pass


def _credentials():
    values = {
        'PAYDUNYA_MASTER_KEY': os.getenv('PAYDUNYA_MASTER_KEY', '').strip(),
        'PAYDUNYA_PRIVATE_KEY': os.getenv('PAYDUNYA_PRIVATE_KEY', '').strip(),
        'PAYDUNYA_TOKEN': os.getenv('PAYDUNYA_TOKEN', '').strip(),
    }
    if not all(values.values()):
        raise PayDunyaError('Les clés PayDunya ne sont pas configurées sur le serveur.')
    return values


def _base_url():
    mode = os.getenv('PAYDUNYA_MODE', 'test').strip().lower()
    if mode not in ('test', 'live'):
        raise PayDunyaError('PAYDUNYA_MODE doit être « test » ou « live ».')
    suffix = 'sandbox-api' if mode == 'test' else 'api'
    return f'https://app.paydunya.com/{suffix}/v1'


def _headers():
    keys = _credentials()
    return {
        'Content-Type': 'application/json',
        'PAYDUNYA-MASTER-KEY': keys['PAYDUNYA_MASTER_KEY'],
        'PAYDUNYA-PRIVATE-KEY': keys['PAYDUNYA_PRIVATE_KEY'],
        'PAYDUNYA-TOKEN': keys['PAYDUNYA_TOKEN'],
    }


def _request(method, endpoint, **kwargs):
    try:
        response = requests.request(
            method, f"{_base_url()}/{endpoint.lstrip('/')}",
            headers=_headers(), timeout=(5, 25), **kwargs
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PayDunyaError('Le prestataire de paiement est momentanément inaccessible.') from exc
    return payload


def create_invoice(*, amount, description, customer_name, phone, email, callback_url, reference):
    payload = _request('POST', 'checkout-invoice/create', json={
        'invoice': {
            'total_amount': int(amount),
            'description': description,
            'customer': {'name': customer_name, 'phone': phone, 'email': email},
            'channels': ['orange-money-mali', 'moov-mali'],
        },
        'store': {'name': 'BarberPro'},
        'custom_data': {'barberpro_reference': reference},
        'actions': {'callback_url': callback_url},
    })
    if payload.get('response_code') != '00' or not payload.get('token'):
        raise PayDunyaError(payload.get('response_text') or 'Impossible de créer la demande de paiement.')
    return payload


def start_softpay(*, mode, payment_token, customer_name, phone, email):
    if mode == 'ORANGE_MONEY':
        endpoint = 'softpay/orange-money-mali'
        data = {
            'orange_money_mali_customer_fullname': customer_name,
            'orange_money_mali_email': email,
            'orange_money_mali_phone_number': phone,
            'orange_money_mali_customer_address': 'Mali',
            'payment_token': payment_token,
        }
    elif mode == 'MOOV':
        endpoint = 'softpay/moov-mali'
        data = {
            'moov_ml_customer_fullname': customer_name,
            'moov_ml_email': email,
            'moov_ml_phone_number': phone,
            'moov_ml_customer_address': 'Mali',
            'payment_token': payment_token,
        }
    else:
        raise PayDunyaError('Réseau mobile non pris en charge.')
    payload = _request('POST', endpoint, json=data)
    if payload.get('success') is not True:
        raise PayDunyaError(payload.get('message') or 'Le réseau a refusé la demande de paiement.')
    return payload


def confirm_invoice(payment_token):
    return _request('GET', f'checkout-invoice/confirm/{payment_token}')
