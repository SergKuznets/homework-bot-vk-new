from http import HTTPStatus
import logging
import os
import random
import sys
import time

import requests
import vk_api
from dotenv import load_dotenv

logging.basicConfig(
    level=logging.DEBUG,
    format=(
        '%(asctime)s, %(levelname)s, %(message)s, '
        '%(name)s, %(funcName)s, %(lineno)d'
    ),
    handlers=[logging.StreamHandler(sys.stdout),
              logging.FileHandler(
                  __file__ + '.log',
                  encoding='utf-8'
    )
    ]
)

load_dotenv()

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """Проверяет доступность переменных окружения."""
    # Список обязательных переменных
    variables = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID
    }
    for var_name, value in variables.items():
        if not value:
            error_message = (
                f'Отсутствует обязательная переменная окружения: {var_name}'
            )
            logging.critical(error_message)
            raise RuntimeError(error_message)


def send_message(vk, message):
    """Отправка сообщения."""
    try:
        vk.messages.send(
            user_id=os.environ['VK_USER_ID'],
            message=message,
            random_id=random.randint(0, 100000)
        )
    except Exception as e:
        logging.error(f'Сбой при отправке сообщения в VK: {e}')
        return False

    logging.debug(f'Бот отправил сообщение: "{message}"')
    return True


class WrongStatusCodeError(Exception):
    """Ошибка при получении некорректного HTTP-кода."""

    pass


def get_api_answer(timestamp):
    """Получение ответа от API."""
    requests_api = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': {
            'from_date': timestamp,
        },
        'timeout': 10,
    }

    logging.info(
        f'Начали запрос к API: '
        f'{requests_api['url']}, '
        f'{requests_api['headers']}, '
        f'{requests_api['params']}, '
    )

    try:
        response = requests.get(**requests_api)
    except requests.RequestException as error:
        raise ConnectionError(
            'Не удалось выполнить запрос к API: '
            'url={url}, headers={headers}, params={params}'.format(
                **requests_api
            )
        )from error

    if response.status_code != HTTPStatus.OK:
        raise WrongStatusCodeError(
            f'Код ответа: {response.status_code}, '
            f'причина: {response.reason}, '
            f'текст ответа: {response.text}'
        )

    return response.json()


def check_response(response):
    """Проверка ответа API."""
    if not isinstance(response, dict):
        raise TypeError('Ответ API должен быть словарём')

    if 'homeworks' not in response:
        raise KeyError('В ответе API отсутствует ключ homeworks')

    if not isinstance(response['homeworks'], list):
        raise TypeError('Поле homeworks должно содержать список')

    return response['homeworks']


def parse_status(homework):
    """Обработка статусов."""
    if 'homework_name' not in homework:
        raise KeyError(
            'В ответе API отсутствует ключ homework_name'
        )

    if 'status' not in homework:
        raise KeyError(
            'В ответе API отсутствует ключ status'
        )

    status = homework['status']

    if status not in HOMEWORK_VERDICTS:
        raise ValueError(
            f'Получен неожиданный статус домашней работы: {status}'
        )

    verdict = HOMEWORK_VERDICTS[status]

    return (
        f'Изменился статус проверки работы '
        f'"{homework["homework_name"]}". {verdict}'
    )


def main():
    """Основная логика работы бота."""
    check_tokens()

    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    last_message = ''

    while True:
        try:
            # Получаем ответ API
            api_response = get_api_answer(timestamp)

            # Проверяем ответ и получаем список домашних работ
            homeworks = check_response(api_response)

            # Проверяем, есть ли новые домашние работы
            if not homeworks:
                logging.debug('В ответе API нет новых статусов')
                continue

            # Получаем первую домашнюю работу
            homework = homeworks[0]

            # Получаем текст вердикта
            current_message = parse_status(homework)

            # Проверяем, изменился ли статус
            if current_message != last_message:
                if send_message(vk, current_message):
                    last_message = current_message

            # Обновляем временную отметку
            timestamp = api_response.get('current_date', timestamp)

        except Exception as error:
            current_message = f'Сбой в работе программы: {error}'
            logging.error(current_message)

            if current_message != last_message:
                if send_message(vk, current_message):
                    last_message = current_message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
